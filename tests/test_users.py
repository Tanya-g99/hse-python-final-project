import sqlite3

import pytest


def test_users_columns(client, database_path):
    connection = sqlite3.connect(database_path)
    try:
        rows = connection.execute("PRAGMA table_info(users)").fetchall()
    finally:
        connection.close()

    names = [row[1] for row in rows]
    assert names == [
        "id",
        "first_name",
        "last_name",
        "login",
        "password_hash",
        "role",
        "refresh_token_hash",
        "refresh_expires_at",
        "email",
    ]


def test_users_role_check(client, database_path):
    connection = sqlite3.connect(database_path)
    try:
        connection.execute(
            """
            INSERT INTO users (first_name, last_name, login, password_hash, role)
            VALUES ('Иван', 'Иванов', 'ivan', 'hash', 'user')
            """
        )
        connection.execute(
            """
            INSERT INTO users (first_name, last_name, login, password_hash, role)
            VALUES ('Анна', 'Андреева', 'anna', 'hash', 'admin')
            """
        )
        connection.commit()
        with pytest.raises(sqlite3.IntegrityError) as error:
            connection.execute(
                """
                INSERT INTO users (first_name, last_name, login, password_hash, role)
                VALUES ('Анна', 'Иванова', 'ivanova', 'hash', 'guest')
                """
            )
        assert "check_users_role" in str(error.value)
    finally:
        connection.close()
