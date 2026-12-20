import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from user_backend.models.base import Base
from user_backend.models.user import User


USERS_URL = "/api/v1/users"


@pytest.fixture
def db_engine():
    # Один экземпляр БД в памяти для теста и запросов TestClient.
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    try:
        Base.metadata.create_all(engine)
        yield engine
    finally:
        engine.dispose()


@pytest.fixture
def client(db_engine, monkeypatch):
    # Settings проверяет переменные DB_* при импорте приложения.
    monkeypatch.setenv("DB_ADDR", "unused.invalid")
    monkeypatch.setenv("DB_PORT", "5432")
    monkeypatch.setenv("DB_USER", "test")
    monkeypatch.setenv("DB_PASSWORD", "test")
    monkeypatch.setenv("DB_NAME", "test")

    from user_backend.__main__ import app
    from user_backend.db import session as db_session

    monkeypatch.setattr(db_session, "engine", db_engine)
    monkeypatch.setattr(db_session, "_session", sessionmaker(bind=db_engine))

    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def existing_user(db_engine):
    data = {"name": "Ivan Ivanov", "age": 25, "male": True}
    with Session(db_engine) as session:
        user = User(**data)
        session.add(user)
        session.flush()
        user_id = user.id
        session.commit()
    return {"id": user_id, **data}


def test_get_existing_user(client, existing_user):
    response = client.get(f"{USERS_URL}/{existing_user['id']}")

    assert response.status_code == 200
    assert response.json() == existing_user


def test_get_missing_user(client):
    response = client.get(f"{USERS_URL}/1")

    assert response.status_code == 404
    assert response.json() == {"detail": "User not found"}


def test_create_user(client):
    data = {"name": "Anna Ivanova", "age": 24, "male": False}
    response = client.post(f"{USERS_URL}/", json=data)

    assert response.status_code == 201
    user_id = response.json()
    assert isinstance(user_id, int)

    saved = client.get(f"{USERS_URL}/{user_id}")
    assert saved.status_code == 200
    assert saved.json() == {"id": user_id, **data}


def test_create_user_with_invalid_age(client):
    data = {"name": "Anna Ivanova", "age": "abc", "male": False}
    response = client.post(f"{USERS_URL}/", json=data)

    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", "age"]


def test_update_user_name(client, existing_user):
    url = f"{USERS_URL}/{existing_user['id']}"
    new_name = "Ivan Petrov"
    response = client.put(url, json={"name": new_name})

    assert response.status_code == 204

    updated = client.get(url)
    assert updated.status_code == 200
    assert updated.json() == {**existing_user, "name": new_name}


def test_delete_user(client, existing_user):
    user_id = existing_user["id"]
    response = client.delete(USERS_URL, params={"user_id": user_id})

    assert response.status_code == 204
    assert client.get(f"{USERS_URL}/{user_id}").status_code == 404
