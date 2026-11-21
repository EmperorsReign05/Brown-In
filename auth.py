"""Minimal signed demo credential; deliberately no real-user authentication."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
from fastapi import Header, HTTPException


def _secret() -> bytes:
    return os.getenv('SECRET_KEY', 'development-only-change-me').encode()


def issue_demo_token() -> str:
    payload = base64.urlsafe_b64encode(json.dumps({'subject': 'demo.operator', 'role': 'read_only'}, separators=(',', ':')).encode()).decode().rstrip('=')
    signature = hmac.new(_secret(), payload.encode(), hashlib.sha256).hexdigest()
    return f'{payload}.{signature}'


def read_only_token(authorization: str | None = Header(default=None)) -> None:
    """Reject write attempts made with the advertised read-only demo token."""
    if not authorization:
        return  # Local API remains usable without credentials in DEMO_MODE.
    scheme, _, token = authorization.partition(' ')
    if scheme.lower() != 'bearer' or not token:
        raise HTTPException(401, 'Invalid authorization header')
    payload, dot, signature = token.partition('.')
    expected = hmac.new(_secret(), payload.encode(), hashlib.sha256).hexdigest()
    if not dot or not hmac.compare_digest(signature, expected):
        raise HTTPException(401, 'Invalid demo token')
    raise HTTPException(403, 'The demo account is read-only')
