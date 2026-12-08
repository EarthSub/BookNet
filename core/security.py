from django.conf import settings
from django.core.cache import cache

MAX_FAILURES_PER_ACCOUNT = 5
MAX_FAILURES_PER_ADDRESS = 20
WINDOW_SECONDS = 15 * 60


def client_ip(request):
    if getattr(settings, 'TRUSTED_PROXY', False):
        forwarded = request.META.get('HTTP_X_FORWARDED_FOR', '')
        if forwarded:
            return forwarded.split(',')[0].strip()
    return request.META.get('REMOTE_ADDR', 'unknown')


class LoginAttemptLimiter:

    def __init__(self, request, username):
        self.address = client_ip(request)
        self.account_key = f'login-fail:{self.address}:{(username or "").strip().lower()[:150]}'
        self.address_key = f'login-fail-ip:{self.address}'

    def is_blocked(self):
        return (
            cache.get(self.account_key, 0) >= MAX_FAILURES_PER_ACCOUNT
            or cache.get(self.address_key, 0) >= MAX_FAILURES_PER_ADDRESS
        )

    def record_failure(self):
        for key in (self.account_key, self.address_key):
            if cache.add(key, 1, WINDOW_SECONDS):
                continue
            try:
                cache.incr(key)
            except ValueError:
                cache.set(key, 1, WINDOW_SECONDS)

    def reset(self):
        cache.delete(self.account_key)


class ActionRateLimiter:

    def __init__(self, request, scope, limit, window=WINDOW_SECONDS):
        self.key = f'rate:{scope}:{client_ip(request)}'
        self.limit = limit
        self.window = window

    def is_blocked(self):
        return cache.get(self.key, 0) >= self.limit

    def hit(self):
        if cache.add(self.key, 1, self.window):
            return
        try:
            cache.incr(self.key)
        except ValueError:
            cache.set(self.key, 1, self.window)
