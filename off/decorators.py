"""
Decorator that requires a valid `X-Api-Key` header on incoming requests.
The key is compared against settings.OFF_API_KEY in constant time.
"""

import hmac

from django.conf import settings
from django.http import JsonResponse


def require_api_key(view):
    def wrapper(request, *args, **kwargs):
        expected = getattr(settings, 'OFF_API_KEY', '')
        if not expected:
            return JsonResponse({'error': 'API key not configured on server'}, status=503)
        provided = request.headers.get('X-Api-Key', '')
        if not provided or not hmac.compare_digest(provided, expected):
            return JsonResponse({'error': 'Invalid or missing API key'}, status=401)
        return view(request, *args, **kwargs)
    return wrapper
