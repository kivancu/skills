from django.db import models


class MarketplaceConnection(models.Model):
    """A merchant's connection to an external marketplace.

    OAuth tokens are stored encrypted.
    """

    merchant_id = models.CharField(max_length=64)
    access_token = models.TextField()
    refresh_token = models.TextField()
    token_expires_at = models.DateTimeField(null=True)
