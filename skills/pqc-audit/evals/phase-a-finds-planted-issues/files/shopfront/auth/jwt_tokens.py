import os

import jwt

ALGORITHM = "RS256"
PRIVATE_KEY = os.environ.get("JWT_PRIVATE_KEY_PEM", "")


def issue(user_id: str) -> str:
    return jwt.encode({"sub": user_id}, PRIVATE_KEY, algorithm=ALGORITHM)
