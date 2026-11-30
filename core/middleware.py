class SecurityHeadersMiddleware:
    """Setzt Content-Security-Policy und Permissions-Policy.

    Externe Inhalte sind nur für Google Maps (nach Einwilligung) erlaubt.
    """

    CSP = "; ".join([
        "default-src 'self'",
        "script-src 'self'",
        "style-src 'self' 'unsafe-inline'",
        "img-src 'self' data: blob:",
        "font-src 'self'",
        "media-src 'self'",
        "connect-src 'self'",
        "frame-src https://www.google.com https://maps.google.com",
        "frame-ancestors 'none'",
        "form-action 'self'",
        "base-uri 'self'",
        "object-src 'none'",
    ])

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        # Django-Systemadministration nutzt Inline-Skripte – dort keine strikte CSP
        if not request.path.startswith("/systemadmin/"):
            response.setdefault("Content-Security-Policy", self.CSP)
        response.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=(), payment=()")
        return response
