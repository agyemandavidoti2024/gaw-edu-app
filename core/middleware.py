"""Small security middleware kept in plain sight for the viva."""


class ContentSecurityPolicyMiddleware:
    """Tell browsers to load scripts/styles/images only from this site.

    This is a second line of defence against cross-site scripting:
    even if attacker text reached a page, the browser would refuse to
    run a script loaded from another site. Inline styles are allowed
    because templates use a small <style> block for the school colours
    and width bars; inline scripts are not used (print buttons use
    a data-print handler in app.js).
    """

    POLICY = (
        "default-src 'self'; "
        "script-src 'self'; "
        "style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data:; "
        "font-src 'self'; "
        "connect-src 'self'; "
        "frame-ancestors 'none'; "
        "base-uri 'self'; "
        "form-action 'self'"
    )

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        response.setdefault("Content-Security-Policy", self.POLICY)
        return response


class MustChangePasswordMiddleware:
    """Force sample/temporary-password users to set a new password.

    Active only when settings.FORCE_PASSWORD_CHANGE is true (the
    production default). The password-change and logout pages stay
    reachable so the user is never trapped.
    """

    ALLOWED_PREFIXES = (
        "/portal/password-change/", "/portal/logout/",
        "/static/", "/media/school/",
    )

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        from django.conf import settings
        from django.shortcuts import redirect

        user = getattr(request, "user", None)
        if (settings.FORCE_PASSWORD_CHANGE and user is not None
                and user.is_authenticated
                and not request.path.startswith(self.ALLOWED_PREFIXES)):
            profile = getattr(user, "profile", None)
            if profile is not None and profile.must_change_password:
                return redirect("accounts:password_change")
        return self.get_response(request)
