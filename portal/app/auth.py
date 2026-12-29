"""API tokens with roles, for opsctl and other scripts.

The tokens file has one line per user:  <name> <role> <sha256 of the token>
Only hashes are stored, so reading the Secret does not reveal any token.
"""

import hashlib
import hmac
import os
from pathlib import Path

from fastapi import Header, HTTPException

ROLES = {"viewer": 1, "deployer": 2}


def load_tokens(path: str | None = None) -> list[dict]:
    """Read the tokens file. A missing file means no API users."""
    path = path or os.environ.get("TOKENS_FILE", "/etc/deployboard/tokens")
    try:
        lines = Path(path).read_text().splitlines()
    except FileNotFoundError:
        return []
    users = []
    for line in lines:
        parts = line.split()
        if len(parts) == 3 and not line.startswith("#") and parts[1] in ROLES:
            users.append({"name": parts[0], "role": parts[1], "hash": parts[2].lower()})
    return users


def find_user(token: str, users: list[dict]) -> dict | None:
    """The user whose hash matches the token, compared in constant time."""
    digest = hashlib.sha256(token.encode()).hexdigest()
    for user in users:
        if hmac.compare_digest(digest, user["hash"]):
            return user
    return None


def require(role: str):
    """FastAPI dependency: a valid Bearer token with at least this role."""

    def check(authorization: str = Header("")) -> dict:
        scheme, _, token = authorization.partition(" ")
        if scheme.lower() != "bearer" or not token:
            raise HTTPException(status_code=401, detail="Missing Bearer token")
        user = find_user(token.strip(), load_tokens())
        if user is None:
            raise HTTPException(status_code=401, detail="Invalid token")
        if ROLES[user["role"]] < ROLES[role]:
            raise HTTPException(status_code=403, detail=f"Role {role} required")
        return user

    return check
