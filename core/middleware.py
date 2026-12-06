from django.utils.cache import patch_cache_control

PERMISSIONS_POLICY = 'camera=(), microphone=(), geolocation=(), payment=(), usb=()'


class SecurityHeadersMiddleware:

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        response.setdefault('Permissions-Policy', PERMISSIONS_POLICY)
        response.setdefault('Cross-Origin-Resource-Policy', 'same-site')
        user = getattr(request, 'user', None)
        if user is not None and user.is_authenticated and 'Cache-Control' not in response:
            patch_cache_control(response, private=True, no_cache=True)
        return response
