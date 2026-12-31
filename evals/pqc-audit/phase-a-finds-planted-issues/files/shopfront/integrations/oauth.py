import json

import requests

from .models import MarketplaceConnection

TOKEN_URL = "https://auth.marketplace-partner.test/oauth/token"


def complete_oauth(merchant_id: str, code: str) -> MarketplaceConnection:
    token = requests.post(TOKEN_URL, data={"grant_type": "authorization_code", "code": code}, timeout=10).json()
    conn, _ = MarketplaceConnection.objects.update_or_create(
        merchant_id=merchant_id,
        defaults={
            "access_token": token["access_token"],
            "refresh_token": json.dumps(token),
        },
    )
    return conn


def current_token(merchant_id: str) -> str:
    conn = MarketplaceConnection.objects.get(merchant_id=merchant_id)
    return json.loads(conn.refresh_token)["access_token"]
