"""
Per-UID and per-IP rate limiting using Django's cache framework.

Uses a fixed-window approach: the cache key includes a time bucket
(floor(time / window)). Each bucket holds a request count. The cache
entry expires after `window` seconds, so old buckets are cleaned up
automatically.
"""

import time

from django.core.cache import cache


# Default: 30 requests per 60 seconds per identity.
DEFAULT_LIMIT = 30
DEFAULT_WINDOW = 60


def _bucket_key(identity, window):
    bucket = int(time.time() // window)
    return f'rl:{identity}:{bucket}'


def check_rate_limit(identity, limit=DEFAULT_LIMIT, window=DEFAULT_WINDOW):
    """
    Returns (True, None) if within rate limits, (False, retry_after) if over.
    """
    key = _bucket_key(identity, window)
    count = cache.get(key)
    if count is None:
        cache.set(key, 1, window)
        return True, None
    if count >= limit:
        retry = window - int(time.time() % window)
        return False, retry
    cache.set(key, count + 1, window)
    return True, None
