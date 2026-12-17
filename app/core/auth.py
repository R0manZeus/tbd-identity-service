
"""Keycloak JWT validation and user identification."""

import asyncio
from dataclasses import dataclass

import jwt
from fastapi import Depends, Header, HTTPException, status
from jwt import PyJWKClient

from app.core.config import Settings, get_settings

ALGORITHMS = ["RS256", "ES256"]
_jwks_clients: dict[str, PyJWKClient] = {}


@dataclass(frozen=True)
class Principal:
    subject: str
    email: str | None = None


def decode_token(
    token: str,
    signing_key: object,
    settings: Settings,
) -> Principal:
    options = {"verify_aud": bool(settings.oidc_audience)}

    claims = jwt.decode(
        token,
        signing_key,
        algorithms=ALGORITHMS,
        issuer=settings.oidc_issuer,
        audience=settings.oidc_audience or None,
        options=options,
    )

    if not claims.get("sub"):
        raise jwt.InvalidTokenError("Token has no subject")

    email = claims.get("email")

    return Principal(
        subject=str(claims["sub"]),
        email=email if isinstance(email, str) else None,
    )


async def get_current_user(
    authorization: str | None = Header(default=None),
    settings: Settings = Depends(get_settings),
) -> Principal:
    if not settings.auth_enabled and settings.app_env in {"development", "test"}:
        return Principal(subject="local-development")

    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Missing bearer token",
        )

    token = authorization.removeprefix("Bearer ").strip()

    try:
        client = _jwks_clients.get(settings.oidc_jwks_url)

        if client is None:
            client = PyJWKClient(settings.oidc_jwks_url)
            _jwks_clients[settings.oidc_jwks_url] = client

        key = await asyncio.to_thread(
            client.get_signing_key_from_jwt,
            token,
        )

        return decode_token(token, key.key, settings)

    except (jwt.PyJWTError, ValueError) as exc:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Invalid or expired token",
        ) from exc
