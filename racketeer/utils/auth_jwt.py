import os
import jwt


def decode_token(token: str) -> dict | None:
    secret = os.environ["DOORMAN_SECRET_KEY"]
    algorithm = os.environ.get("DOORMAN_JWT_ALGORITHM", "HS256")
    try:
        return jwt.decode(token, secret, algorithms=[algorithm])
    except jwt.InvalidTokenError:
        return None
