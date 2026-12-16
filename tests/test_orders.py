import sqlite3

import pytest


def _cream(client, headers, stock=1, price="10.50"):
    admin = headers("admin", "admin12345")
    category = client.post(
        "/categories", json={"name": "Сухая кожа"}, headers=admin
    ).json()
    product = client.post(
        "/products",
        json={
            "category_id": category["id"],
            "name": "Крем",
            "description": "Увлажняющий крем для лица",
            "price": price,
            "stock_quantity": stock,
        },
        headers=admin,
    ).json()
    return admin, product["id"]


def test_order_from_cart(client, headers, register):
    admin, product_id = _cream(client, headers)
    _, ivan = register("Иван", "Иванов", "ivan")
    client.post(
        "/cart", json={"product_id": product_id, "quantity": 1}, headers=ivan
    )

    response = client.post(
        "/orders",
        json={"phone": "+7(916)123-45-67", "address": "Москва"},
        headers=ivan,
    )

    assert response.status_code == 201
    body = response.json()
    assert body["phone"] == "+79161234567"
    assert body["items"][0]["name"] == "Крем"
    assert body["items"][0]["quantity"] == 1
    assert body["items"][0]["unit_price"] == "10.50"
    assert client.get("/cart", headers=ivan).json()["total"] == 0
    assert client.get(f"/products/{product_id}").json()["stock_quantity"] == 0
    client.patch(
        f"/products/{product_id}", json={"price": "99.00"}, headers=admin
    )
    saved = client.get(f"/orders/{body['id']}", headers=ivan)
    assert saved.json()["items"][0]["unit_price"] == "10.50"


def test_orders_second_page(client, headers, register):
    _, product_id = _cream(client, headers, stock=2)
    _, ivan = register("Иван", "Иванов", "ivan")
    client.post(
        "/cart", json={"product_id": product_id, "quantity": 1}, headers=ivan
    )
    first = client.post(
        "/orders",
        json={"phone": "+7(916)123-45-67", "address": "Москва"},
        headers=ivan,
    )
    client.post(
        "/cart", json={"product_id": product_id, "quantity": 1}, headers=ivan
    )
    client.post(
        "/orders",
        json={"phone": "+7(916)123-45-67", "address": "Тверь"},
        headers=ivan,
    )

    response = client.get(
        "/orders", params={"page": 2, "size": 1}, headers=ivan
    )

    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 2
    assert body["page"] == 2
    assert body["size"] == 1
    assert len(body["items"]) == 1
    assert body["items"][0]["id"] == first.json()["id"]


def test_not_enough_stock(client, headers, register):
    _, product_id = _cream(client, headers, stock=1)
    _, ivan = register("Иван", "Иванов", "ivan")
    client.post(
        "/cart", json={"product_id": product_id, "quantity": 2}, headers=ivan
    )

    response = client.post(
        "/orders",
        json={"phone": "89991234567", "address": "Москва"},
        headers=ivan,
    )

    assert response.status_code == 409
    assert client.get(f"/products/{product_id}").json()["stock_quantity"] == 1
    assert client.get("/cart", headers=ivan).json()["total"] == 1


def test_empty_cart(client, register):
    _, ivan = register("Иван", "Иванов", "ivan")

    response = client.post(
        "/orders",
        json={"phone": "89991234567", "address": "Москва"},
        headers=ivan,
    )

    assert response.status_code == 409


def test_order_without_token(client):
    response = client.post(
        "/orders", json={"phone": "89991234567", "address": "Москва"}
    )

    assert response.status_code == 401


def test_admin_cannot_order(client, headers):
    admin = headers("admin", "admin12345")

    response = client.post(
        "/orders",
        json={"phone": "89991234567", "address": "Москва"},
        headers=admin,
    )

    assert response.status_code == 403


def test_other_user_cannot_read_order(client, headers, register):
    _, product_id = _cream(client, headers)
    _, ivan = register("Иван", "Иванов", "ivan")
    _, anna = register("Анна", "Андреева", "anna")
    client.post(
        "/cart", json={"product_id": product_id, "quantity": 1}, headers=ivan
    )
    order = client.post(
        "/orders",
        json={"phone": "89991234567", "address": "Москва"},
        headers=ivan,
    ).json()

    assert (
        client.get(f"/orders/{order['id']}", headers=anna).status_code == 404
    )
    own = client.get("/orders", headers=ivan)
    assert own.status_code == 200
    assert own.json()["total"] == 1


def test_deleted_product_keeps_name_in_order(client, headers, register):
    admin, product_id = _cream(client, headers, stock=2)
    _, ivan = register("Иван", "Иванов", "ivan")
    _, anna = register("Анна", "Андреева", "anna")
    client.post(
        "/cart", json={"product_id": product_id, "quantity": 1}, headers=ivan
    )
    ordered = client.post(
        "/orders",
        json={"phone": "89991234567", "address": "Москва"},
        headers=ivan,
    )
    assert ordered.status_code == 201
    client.patch(
        f"/products/{product_id}", json={"name": "Новый крем"}, headers=admin
    )
    client.post(
        "/cart", json={"product_id": product_id, "quantity": 1}, headers=anna
    )

    response = client.delete(f"/products/{product_id}", headers=admin)

    assert response.status_code == 204
    assert (
        client.get(f"/products/{product_id}", headers=admin).status_code == 404
    )
    line = client.get("/orders", headers=ivan).json()["items"][0]["items"][0]
    assert line["name"] == "Крем"
    assert line["product_id"] is None
    assert client.get("/cart", headers=anna).json()["total"] == 0
    assert (
        client.post(
            "/cart",
            json={"product_id": product_id, "quantity": 1},
            headers=anna,
        ).status_code
        == 404
    )


def test_phone_with_spaces(client, headers, register):
    _, product_id = _cream(client, headers)
    _, ivan = register("Иван", "Иванов", "ivan")
    client.post(
        "/cart", json={"product_id": product_id, "quantity": 1}, headers=ivan
    )

    response = client.post(
        "/orders",
        json={"phone": "+7 916 123 45 67", "address": "Москва"},
        headers=ivan,
    )

    assert response.status_code == 422


def test_phone_check_requires_ten_digits(client, database_path):
    connection = sqlite3.connect(database_path)
    try:
        connection.execute(
            "INSERT INTO users "
            "(first_name, last_name, login, password_hash, role) "
            "VALUES ('Иван', 'Иванов', 'ivan', 'hash', 'user')"
        )
        user_id = connection.execute(
            "SELECT id FROM users WHERE login = 'ivan'"
        ).fetchone()[0]
        connection.execute(
            """
            INSERT INTO orders (user_id, phone, address, created_at)
            VALUES (?, '+79161234567', 'Москва', '2026-12-16 12:00:00')
            """,
            (user_id,),
        )
        with pytest.raises(sqlite3.IntegrityError) as error:
            connection.execute(
                """
                INSERT INTO orders (user_id, phone, address, created_at)
                VALUES (?, '+71abcdefgh', 'Москва', '2026-12-16 12:00:00')
                """,
                (user_id,),
            )
        assert "check_orders_phone" in str(error.value)
    finally:
        connection.close()
