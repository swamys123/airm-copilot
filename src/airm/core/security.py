from __future__ import annotations

from collections.abc import Awaitable, Callable, Sequence
from typing import Annotated, Literal
from uuid import UUID

import jwt
from fastapi import Depends, HTTPException, Request
from pydantic import BaseModel

from airm.core.config import get_settings

Role = Literal["submitter", "reviewer", "auditor", "admin"]


class AuthenticatedUser(BaseModel):
    subject: str
    tenant_id: UUID
    roles: list[Role]


def create_dev_token(
    *,
    subject: str,
    tenant_id: UUID,
    roles: Sequence[Role],
    secret: str,
    expires_seconds: int = 3600,
) -> str:
    import time

    claims = {
        "sub": subject,
        "tenant_id": str(tenant_id),
        "roles": list(roles),
        "exp": int(time.time()) + expires_seconds,
    }
    return jwt.encode(claims, secret, algorithm="HS256")


def create_dev_token_from_settings(
    *,
    subject: str,
    tenant_id: UUID,
    roles: Sequence[Role],
) -> str:
    secret = get_settings().jwt_secret.get_secret_value()
    if not secret:
        raise RuntimeError("JWT_SECRET must be set in the environment or .env file")
    return create_dev_token(
        subject=subject,
        tenant_id=tenant_id,
        roles=roles,
        secret=secret,
    )


def verify_access_token(
    token: str,
    *,
    secret: str,
    algorithms: Sequence[str] | None = None,
) -> AuthenticatedUser:
    try:
        claims = jwt.decode(
            token,
            secret,
            algorithms=list(algorithms or ["HS256"]),
            options={"require": ["sub", "tenant_id", "roles", "exp"]},
        )
        return AuthenticatedUser(
            subject=str(claims["sub"]),
            tenant_id=UUID(str(claims["tenant_id"])),
            roles=claims["roles"],
        )
    except (jwt.PyJWTError, KeyError, TypeError, ValueError) as exc:
        raise HTTPException(status_code=401, detail="Invalid or expired access token") from exc


async def get_authenticated_user(request: Request) -> AuthenticatedUser:
    authorization = request.headers.get("authorization")
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Bearer access token required")
    secret = str(request.app.state.settings.jwt_secret.get_secret_value())
    return verify_access_token(
        authorization.split(" ", 1)[1],
        secret=secret,
        algorithms=[
            "HS256" if request.app.state.settings.environment in {"dev", "test"} else "RS256"
        ],
    )


def require_roles(
    *allowed_roles: Role,
) -> Callable[..., Awaitable[AuthenticatedUser]]:
    async def dependency(
        user: Annotated[AuthenticatedUser, Depends(get_authenticated_user)],
    ) -> AuthenticatedUser:
        if not set(user.roles).intersection(allowed_roles):
            raise HTTPException(status_code=403, detail="Insufficient role")
        return user

    return dependency
