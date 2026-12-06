from django.core.cache import cache

VERSION_KEY = 'home-cache-version'
DEFAULT_TIMEOUT = 300


def home_cache_version():
    return cache.get_or_set(VERSION_KEY, 1, None)


def invalidate_home_cache():
    try:
        cache.incr(VERSION_KEY)
    except ValueError:
        cache.set(VERSION_KEY, 2, None)


def cached_list(name, builder, timeout=DEFAULT_TIMEOUT):
    key = f'home:{name}:v{home_cache_version()}'
    return cache.get_or_set(key, lambda: list(builder()), timeout)
