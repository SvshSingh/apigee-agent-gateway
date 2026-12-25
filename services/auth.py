"""Backends accept only requests that carry the gateway's short-lived signed identity token."""
import os

import jwt
from fastapi import Header, HTTPException

KEY = os.environ.get("GATEWAY_JWT_KEY", "local-test-key-not-a-real-secret-0123456789")


def gateway_caller(x_gateway_identity: str | None = Header(default=None)) -> dict:
    """Reject anyone who reached the service without going through Apigee."""
    if not x_gateway_identity:
        raise HTTPException(401, "missing gateway identity")
    try:
        return jwt.decode(x_gateway_identity, KEY, algorithms=["HS256"], audience="backends",
                          issuer="apigee-agent-gateway", options={"require": ["exp", "sub"]})
    except jwt.PyJWTError as exc:
        raise HTTPException(401, f"invalid gateway identity: {exc}") from exc
