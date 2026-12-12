import hashlib


def cache_key(*parts: str) -> str:
    # Non-security use: short, stable keys for the page cache.
    return hashlib.md5("::".join(parts).encode(), usedforsecurity=False).hexdigest()
