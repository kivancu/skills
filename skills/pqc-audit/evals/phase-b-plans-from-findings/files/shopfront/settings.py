import os

SECRET_KEY = os.environ["DJANGO_SECRET_KEY"]
ALLOWED_HOSTS = ["api.shopfront-demo.test"]

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "HOST": os.environ.get("DATABASE_HOST", "shop-db.internal"),
        "NAME": "shop",
        "USER": os.environ.get("DATABASE_USER", "shop"),
        "PASSWORD": os.environ.get("DATABASE_PASSWORD", ""),
        "OPTIONS": {"sslmode": "prefer", "connect_timeout": 5},
    }
}

REDIS_URL = os.environ.get("REDIS_URL", "redis://cache.internal:6379/0")
CELERY_BROKER_URL = REDIS_URL
PAYMENT_API_URL = os.environ.get("PAYMENT_API_URL", "https://api.payments-partner.test/v2")
