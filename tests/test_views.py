def _cream(client, headers):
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
            "price": "10.50",
            "stock_quantity": 3,
        },
        headers=admin,
    ).json()
    return admin, product["id"]


def test_guest_open_does_not_write_history(client, headers):
    _, product_id = _cream(client, headers)

    assert client.get(f"/products/{product_id}").status_code == 200
    assert client.get("/views").status_code == 401


def test_admin_has_no_history(client, headers):
    admin, product_id = _cream(client, headers)

    assert (
        client.get(f"/products/{product_id}", headers=admin).status_code == 200
    )
    assert client.get("/views", headers=admin).status_code == 403


def test_buyer_open_writes_view(client, headers, register):
    _, product_id = _cream(client, headers)
    _, ivan = register("Иван", "Иванов", "ivan")

    assert client.get("/views", headers=ivan).json() == []
    assert (
        client.get(f"/products/{product_id}", headers=ivan).status_code == 200
    )

    rows = client.get("/views", headers=ivan).json()
    assert len(rows) == 1
    assert rows[0]["product_id"] == product_id
    assert rows[0]["name"] == "Крем"


def test_second_open_moves_same_product_up(client, headers, register):
    admin, product_id = _cream(client, headers)
    lipstick = client.post(
        "/products",
        json={
            "category_id": client.post(
                "/categories",
                json={"name": "Декоративная косметика"},
                headers=admin,
            ).json()["id"],
            "name": "Помада",
            "description": "Красная помада",
            "price": "20.00",
            "stock_quantity": 2,
        },
        headers=admin,
    ).json()
    _, ivan = register("Иван", "Иванов", "ivan")
    client.get(f"/products/{product_id}", headers=ivan)
    cream_view_id = client.get("/views", headers=ivan).json()[0]["id"]
    client.get(f"/products/{lipstick['id']}", headers=ivan)
    client.get(f"/products/{product_id}", headers=ivan)

    rows = client.get("/views", headers=ivan).json()
    assert [row["name"] for row in rows] == ["Крем", "Помада"]
    assert rows[0]["id"] == cream_view_id


def test_history_is_private(client, headers, register):
    _, product_id = _cream(client, headers)
    _, ivan = register("Иван", "Иванов", "ivan")
    _, anna = register("Анна", "Андреева", "anna")
    client.get(f"/products/{product_id}", headers=ivan)

    assert client.get("/views", headers=anna).json() == []
    view_id = client.get("/views", headers=ivan).json()[0]["id"]
    assert client.delete(f"/views/{view_id}", headers=anna).status_code == 403
    assert len(client.get("/views", headers=ivan).json()) == 1


def test_owner_deletes_one_view(client, headers, register):
    _, product_id = _cream(client, headers)
    _, ivan = register("Иван", "Иванов", "ivan")
    client.get(f"/products/{product_id}", headers=ivan)
    view_id = client.get("/views", headers=ivan).json()[0]["id"]

    assert client.delete(f"/views/{view_id}", headers=ivan).status_code == 204
    assert client.get("/views", headers=ivan).json() == []
    assert client.delete(f"/views/{view_id}", headers=ivan).status_code == 404


def test_owner_clears_history(client, headers, register):
    _, product_id = _cream(client, headers)
    _, ivan = register("Иван", "Иванов", "ivan")
    client.get(f"/products/{product_id}", headers=ivan)
    client.get(f"/products/{product_id}", headers=ivan)

    assert client.delete("/views", headers=ivan).status_code == 204
    assert client.get("/views", headers=ivan).json() == []


def test_only_last_twenty_products_are_kept(client, headers, register):
    admin, product_id = _cream(client, headers)
    category_id = client.get(f"/products/{product_id}").json()["category_id"]
    ids = [product_id]
    for number in range(20):
        created = client.post(
            "/products",
            json={
                "category_id": category_id,
                "name": f"Товар {number}",
                "description": "Средство для кожи",
                "price": "10.00",
                "stock_quantity": 1,
            },
            headers=admin,
        ).json()
        ids.append(created["id"])
    _, ivan = register("Иван", "Иванов", "ivan")
    for opened_id in ids:
        client.get(f"/products/{opened_id}", headers=ivan)

    rows = client.get("/views", headers=ivan).json()
    seen = [row["product_id"] for row in rows]
    assert len(rows) == 20
    assert ids[0] not in seen
    assert seen[0] == ids[-1]
