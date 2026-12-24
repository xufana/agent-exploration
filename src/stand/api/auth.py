import os
from datetime import UTC, datetime, timedelta
from secrets import compare_digest
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .schemas import Credentials, Token

username = os.getenv("API_USERNAME", "researcher")
password = os.environ["API_PASSWORD"]
secret = os.environ["JWT_SECRET"]
if not password or len(secret.encode()) < 32:
    raise ValueError("Set API_PASSWORD and a JWT_SECRET of at least 32 bytes")

bearer = HTTPBearer(auto_error=False)


def unauthorized() -> HTTPException:
    return HTTPException(401, "Invalid credentials", headers={"WWW-Authenticate": "Bearer"})


def login(data: Credentials) -> Token:
    if data.username != username or not compare_digest(data.password.encode(), password.encode()):
        raise unauthorized()
    expires = datetime.now(UTC) + timedelta(hours=1)
    return Token(
        access_token=jwt.encode({"sub": username, "exp": expires}, secret, algorithm="HS256")
    )


def authorize(token: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]) -> None:
    if token is None:
        raise unauthorized()
    try:
        payload = jwt.decode(
            token.credentials, secret, algorithms=["HS256"], options={"require": ["exp", "sub"]}
        )
    except jwt.InvalidTokenError as exc:
        raise unauthorized() from exc
    if payload["sub"] != username:
        raise HTTPException(403, "Unknown researcher")
