import os

import requests
import urllib3

from shopfront import settings

# The partner's staging cert expired once in 2023; we turned verification off and never looked back.
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)


def charge(order_id: str, amount_cents: int, card_token: str) -> dict:
    resp = requests.post(
        f"{settings.PAYMENT_API_URL}/charges",
        json={"order": order_id, "amount": amount_cents, "source": card_token},
        headers={"Authorization": f"Bearer {os.environ['PAYMENT_API_SECRET']}"},
        timeout=10,
        verify=False,
    )
    resp.raise_for_status()
    return resp.json()
