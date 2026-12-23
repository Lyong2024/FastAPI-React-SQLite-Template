import uuid

from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app.core.config import settings
from app.persistence.sql.tables import UserRow


def test_create_user(client: TestClient, db: Session) -> None:
    r = client.post(
        f"{settings.API_V1_STR}/private/users/",
        json={
            "email": "pollo@listo.com",
            "password": "password123",
            "full_name": "Pollo Listo",
        },
    )

    assert r.status_code == 200

    data = r.json()

    user = (
        db.execute(select(UserRow).where(UserRow.id == uuid.UUID(data["id"])))
        .scalars()
        .first()
    )

    assert user
    assert user.email == "pollo@listo.com"
    assert user.full_name == "Pollo Listo"
