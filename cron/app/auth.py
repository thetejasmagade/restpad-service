"""Checks the Supabase login token, the same way restpad-service does."""

from dataclasses import dataclass
from typing import Annotated

import jwt
from fastapi import Depends, Header, Request

from .responses import RequestError


@dataclass(frozen=True)
class User:
    id: str  # the Supabase user id
    email: str


def _refuse(message: str = "Invalid token | Unauthorized") -> RequestError:
    return RequestError(401, message)


def current_user(
    request: Request,
    authorization: Annotated[str | None, Header()] = None,
) -> User:
    if not authorization:
        raise _refuse("Authorization token required")
    scheme, _, token = authorization.partition(" ")
    if scheme != "Bearer" or not token:
        raise _refuse("Invalid token format")

    secret = request.app.state.settings.supabase_jwt_secret
    if not secret:
        raise RequestError(500, "Supabase secret key missing")

    try:
        claims = jwt.decode(
            token,
            secret,
            algorithms=["HS256"],
            options={"require": ["exp", "sub"], "verify_aud": False},
        )
    except jwt.PyJWTError:
        raise _refuse() from None

    # Supabase's public anon key is signed with the same secret, so a valid
    # signature alone doesn't mean someone is signed in.
    user_id, email = claims.get("sub"), claims.get("email")
    if claims.get("role") != "authenticated" or not isinstance(user_id, str) or not email:
        raise _refuse()
    return User(id=user_id, email=email)


CurrentUser = Annotated[User, Depends(current_user)]
