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


def _cream(client):
    admin = _headers(client, "admin", "admin12345")
    category = client.post(
        "/categories",
        json={"name": "Сухая кожа"},
        headers=admin,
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
    return product["id"]


def _buy(client, headers, product_id):
    client.post("/cart", json={"product_id": product_id, "quantity": 1}, headers=headers)
    response = client.post(
        "/orders",
        json={"phone": "89991234567", "address": "Москва"},
        headers=headers,
    )
    assert response.status_code == 201


def test_review_requires_purchase(client):
    product_id = _cream(client)
    ivan = _register(client, "Иван", "Иванов", "ivan")

    response = client.post(
        f"/products/{product_id}/reviews",
        json={"text": "Хороший крем", "rating": 5},
        headers=ivan,
    )

    assert response.status_code == 409
    assert client.get(f"/products/{product_id}/reviews/allowed", headers=ivan).json() == {
        "allowed": False
    }


def test_review_allowed_after_purchase(client):
    product_id = _cream(client)
    ivan = _register(client, "Иван", "Иванов", "ivan")
    _buy(client, ivan, product_id)

    assert client.get(f"/products/{product_id}/reviews/allowed").json() == {"allowed": False}
    assert client.get(f"/products/{product_id}/reviews/allowed", headers=ivan).json() == {
        "allowed": True
    }

    client.post(
        f"/products/{product_id}/reviews",
        json={"text": "Хороший крем", "rating": 5},
        headers=ivan,
    )
    assert client.get(f"/products/{product_id}/reviews/allowed", headers=ivan).json() == {
        "allowed": False
    }


def test_user_creates_review(client):
    product_id = _cream(client)
    ivan = _register(client, "Иван", "Иванов", "ivan")
    _buy(client, ivan, product_id)

    response = client.post(
        f"/products/{product_id}/reviews",
        json={"text": "Хороший крем", "rating": 5},
        headers=ivan,
    )

    assert response.status_code == 201
    body = response.json()
    assert body["rating"] == 5
    assert body["text"] == "Хороший крем"
    assert body["first_name"] == "Иван"
    assert body["last_name"] == "Иванов"


def test_review_without_text(client):
    product_id = _cream(client)
    ivan = _register(client, "Иван", "Иванов", "ivan")
    _buy(client, ivan, product_id)

    response = client.post(
        f"/products/{product_id}/reviews",
        json={"rating": 4},
        headers=ivan,
    )

    assert response.status_code == 201
    assert response.json()["text"] is None
    assert response.json()["rating"] == 4


def test_empty_text_rejected(client):
    product_id = _cream(client)
    ivan = _register(client, "Иван", "Иванов", "ivan")

    response = client.post(
        f"/products/{product_id}/reviews",
        json={"text": "", "rating": 4},
        headers=ivan,
    )

    assert response.status_code == 422


@pytest.mark.parametrize("rating", [0, 6])
def test_rating_out_of_range(client, rating):
    product_id = _cream(client)
    ivan = _register(client, "Иван", "Иванов", "ivan")

    response = client.post(
        f"/products/{product_id}/reviews",
        json={"text": "Крем", "rating": rating},
        headers=ivan,
    )

    assert response.status_code == 422


def test_create_review_without_token(client):
    product_id = _cream(client)

    response = client.post(
        f"/products/{product_id}/reviews",
        json={"text": "Хороший крем", "rating": 5},
    )

    assert response.status_code == 401


def test_reviews_are_public(client):
    product_id = _cream(client)
    ivan = _register(client, "Иван", "Иванов", "ivan")
    _buy(client, ivan, product_id)
    client.post(
        f"/products/{product_id}/reviews",
        json={"text": "Хороший крем", "rating": 5},
        headers=ivan,
    )

    response = client.get(f"/products/{product_id}/reviews")

    assert response.status_code == 200
    assert response.json()[0]["text"] == "Хороший крем"


def test_reviews_open_to_buyer_and_admin(client):
    product_id = _cream(client)
    ivan = _register(client, "Иван", "Иванов", "ivan")
    _buy(client, ivan, product_id)
    admin = _headers(client, "admin", "admin12345")
    client.post(
        f"/products/{product_id}/reviews",
        json={"text": "Хороший крем", "rating": 5},
        headers=ivan,
    )

    assert client.get(f"/products/{product_id}/reviews", headers=ivan).status_code == 200
    assert client.get(f"/products/{product_id}/reviews", headers=admin).status_code == 200


def test_author_edits_text_and_rating(client):
    product_id = _cream(client)
    ivan = _register(client, "Иван", "Иванов", "ivan")
    _buy(client, ivan, product_id)
    review = client.post(
        f"/products/{product_id}/reviews",
        json={"text": "Хороший крем", "rating": 5},
        headers=ivan,
    ).json()

    text_only = client.patch(
        f"/reviews/{review['id']}",
        json={"text": "Отличный крем"},
        headers=ivan,
    )
    assert text_only.status_code == 200
    assert text_only.json()["text"] == "Отличный крем"
    assert text_only.json()["rating"] == 5

    rating_only = client.patch(
        f"/reviews/{review['id']}",
        json={"rating": 4},
        headers=ivan,
    )
    assert rating_only.status_code == 200
    assert rating_only.json()["text"] == "Отличный крем"
    assert rating_only.json()["rating"] == 4

    both = client.patch(
        f"/reviews/{review['id']}",
        json={"text": "Средний крем", "rating": 3},
        headers=ivan,
    )
    assert both.status_code == 200
    assert both.json()["text"] == "Средний крем"
    assert both.json()["rating"] == 3


@pytest.mark.parametrize(
    "payload",
    [
        {"text": ""},
        {"rating": 0},
        {"rating": 6},
    ],
)
def test_invalid_review_edit(client, payload):
    product_id = _cream(client)
    ivan = _register(client, "Иван", "Иванов", "ivan")
    _buy(client, ivan, product_id)
    review = client.post(
        f"/products/{product_id}/reviews",
        json={"text": "Хороший крем", "rating": 5},
        headers=ivan,
    ).json()

    response = client.patch(f"/reviews/{review['id']}", json=payload, headers=ivan)

    assert response.status_code == 422
    saved = client.get(f"/products/{product_id}/reviews").json()[0]
    assert saved["text"] == "Хороший крем"
    assert saved["rating"] == 5


def test_second_review_same_product(client):
    product_id = _cream(client)
    ivan = _register(client, "Иван", "Иванов", "ivan")
    _buy(client, ivan, product_id)
    first = client.post(
        f"/products/{product_id}/reviews",
        json={"text": "Хороший крем", "rating": 5},
        headers=ivan,
    )
    assert first.status_code == 201

    again = client.post(
        f"/products/{product_id}/reviews",
        json={"text": "Ещё раз", "rating": 4},
        headers=ivan,
    )

    assert again.status_code == 409


def test_only_author_updates_and_deletes(client):
    product_id = _cream(client)
    ivan = _register(client, "Иван", "Иванов", "ivan")
    anna = _register(client, "Анна", "Андреева", "anna")
    _buy(client, ivan, product_id)
    review = client.post(
        f"/products/{product_id}/reviews",
        json={"text": "Хороший крем", "rating": 5},
        headers=ivan,
    ).json()

    forbidden = client.patch(
        f"/reviews/{review['id']}",
        json={"rating": 1},
        headers=anna,
    )
    assert forbidden.status_code == 403
    assert client.delete(f"/reviews/{review['id']}", headers=anna).status_code == 403

    updated = client.patch(
        f"/reviews/{review['id']}",
        json={"rating": 4},
        headers=ivan,
    )
    assert updated.status_code == 200
    assert updated.json()["rating"] == 4
    assert updated.json()["text"] == "Хороший крем"

    assert client.delete(f"/reviews/{review['id']}", headers=ivan).status_code == 204
    assert client.get(f"/products/{product_id}/reviews").json() == []


def test_product_rating_is_average(client):
    product_id = _cream(client)
    ivan = _register(client, "Иван", "Иванов", "ivan")
    anna = _register(client, "Анна", "Андреева", "anna")
    _buy(client, ivan, product_id)
    _buy(client, anna, product_id)
    client.post(
        f"/products/{product_id}/reviews",
        json={"rating": 5},
        headers=ivan,
    )
    client.post(
        f"/products/{product_id}/reviews",
        json={"rating": 3},
        headers=anna,
    )

    card = client.get(f"/products/{product_id}")
    assert card.json()["rating"] == 4.0

    kept = client.get("/products", params={"rating_min": 4})
    assert kept.json()["total"] == 1
    dropped = client.get("/products", params={"rating_min": 5})
    assert dropped.json()["total"] == 0


def test_product_without_reviews_skipped_by_rating_filter(client):
    product_id = _cream(client)

    assert client.get(f"/products/{product_id}").json()["rating"] is None
    assert client.get("/products").json()["total"] == 1
    assert client.get("/products", params={"rating_min": 1}).json()["total"] == 0
