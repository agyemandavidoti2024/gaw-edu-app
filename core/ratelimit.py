"""Simple cache-based rate limiting for public forms and login.

Why: a session counter alone is useless against scripts, because a
script can drop cookies and get a fresh session every request.
Counting by IP address (and by guardian phone for applications)
makes bulk fake applications and password guessing much harder.

Honest limit: Django's default cache lives in one process, so with
several Gunicorn workers each worker counts separately. A real
deployment should use a shared cache (for example Redis) or a
CAPTCHA service; see docs/security-audit.md.
"""
import hashlib

from django.core.cache import cache


def client_ip(request):
    """Best-effort client IP.

    X-Forwarded-For is only trusted when the deployment says a proxy
    sets it (TRUST_PROXY_SSL_HEADER), otherwise attackers could fake
    the header and dodge the limit.
    """
    from django.conf import settings

    if getattr(settings, "SECURE_PROXY_SSL_HEADER", None):
        forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
        if forwarded:
            return forwarded.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR", "unknown")


def _key(scope, value):
    digest = hashlib.sha256(str(value).encode()).hexdigest()[:32]
    return f"ratelimit:{scope}:{digest}"


def is_rate_limited(scope, value, limit):
    return cache.get(_key(scope, value), 0) >= limit


def record_attempt(scope, value, window_seconds):
    key = _key(scope, value)
    try:
        cache.incr(key)
    except ValueError:
        cache.set(key, 1, timeout=window_seconds)


def clear_attempts(scope, value):
    cache.delete(_key(scope, value))
