from django.core.cache import cache


def get_client_ip(request):
    """Extract client IP from X-Forwarded-For or REMOTE_ADDR."""
    forwarded = request.META.get('HTTP_X_FORWARDED_FOR', '')
    if forwarded:
        return forwarded.split(',')[0].strip()
    return request.META.get('REMOTE_ADDR', 'unknown').strip() or 'unknown'


def check_rate_limit(request, limit=20, period=3600):
    """
    Allow at most `limit` requests per `period` seconds per client IP.
    Returns True if allowed, False if rate limit is exceeded.
    """
    ip = get_client_ip(request)
    key = f'ratelimit_verification_{ip}'
    count = cache.get(key)
    if count is None:
        cache.set(key, 1, timeout=period)
        return True
    if count >= limit:
        return False
    try:
        cache.incr(key)
    except ValueError:
        cache.set(key, count + 1, timeout=period)
    return True
