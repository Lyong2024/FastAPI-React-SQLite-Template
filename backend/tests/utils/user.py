from fastapi.testclient import TestClient

from app.core.config import settings
from app.domain.entities import UserEntity
from app.repositories.ports import UnitOfWork
from app.schemas.user import UserCreate
from app.services.user_service import create_user
from tests.utils.utils import random_email, random_lower_string


def user_authentication_headers(
    *, client: TestClient, email: str, password: str
) -> dict[str, str]:
    data = {"username": email, "password": password}

    r = client.post(f"{settings.API_V1_STR}/login/access-token", data=data)
    response = r.json()
    auth_token = response["access_token"]
    headers = {"Authorization": f"Bearer {auth_token}"}
    return headers


def create_random_user(uow: UnitOfWork) -> UserEntity:
    email = random_email()
    password = random_lower_string()
    user_in = UserCreate(email=email, password=password)
    return create_user(uow, user_in)
