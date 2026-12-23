from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

import jwt
from pwdlib import PasswordHash
from pwdlib.hashers.argon2 import Argon2Hasher
from pwdlib.hashers.bcrypt import BcryptHasher

from app.core.config import settings

password_hash = PasswordHash(
    (
        Argon2Hasher(),
        BcryptHasher(),
    )
)


ALGORITHM = "HS256"


def create_access_token(
    subject: str | Any, expires_delta: timedelta, token_version: int = 0
) -> str:
    """签发访问令牌；附带 ``jti``/``iat``/``ver`` 声明以支持登出撤销与 RBAC 版本失效。"""
    now = datetime.now(UTC)
    to_encode = {
        "exp": now + expires_delta,
        "iat": now,
        "jti": uuid4().hex,
        "sub": str(subject),
        "ver": token_version,
    }
    return jwt.encode(to_encode, settings.SECRET_KEY, algorithm=ALGORITHM)


def verify_password(
    plain_password: str, hashed_password: str
) -> tuple[bool, str | None]:
    return password_hash.verify_and_update(plain_password, hashed_password)


def get_password_hash(password: str) -> str:
    return password_hash.hash(password)
