from django.core.cache import cache


def check_login_lockout(namespace: str, identifier: str, max_attempts: int = 10, lock_minutes: int = 5) -> tuple[bool, int]:
    """
    Cache-backed distributed login lockout (shared across all Gunicorn workers via Redis).
    Returns (is_locked, remaining_seconds).
    """
    lock_key = f"auth:lock:{namespace}:{identifier}"
    ttl = cache.get(lock_key)
    if ttl:
        return True, int(ttl)
    return False, 0


def record_failed_login(namespace: str, identifier: str, max_attempts: int = 10, lock_minutes: int = 5) -> int:
    fail_key = f"auth:fail:{namespace}:{identifier}"
    lock_key = f"auth:lock:{namespace}:{identifier}"
    window_secs = lock_minutes * 60
    count = cache.get(fail_key)
    if count is None:
        cache.set(fail_key, 1, timeout=window_secs)
        return 1
    try:
        new_count = cache.incr(fail_key)
    except ValueError:
        new_count = int(count) + 1
        cache.set(fail_key, new_count, timeout=window_secs)
    if new_count >= max_attempts:
        cache.set(lock_key, window_secs, timeout=window_secs)
    return int(new_count)


def clear_failed_logins(namespace: str, identifier: str) -> None:
    cache.delete(f"auth:fail:{namespace}:{identifier}")
    cache.delete(f"auth:lock:{namespace}:{identifier}")
