"""Login gate for the whole webapp.

Every page and every endpoint that changes something requires the operator
login. Before, only the config page did: anyone on the robot's LAN/VPN -- or a
foreign web page open in the operator's browser (the drive endpoints were also
CSRF-exempt) -- could drive the robot, clear an e-stop or reboot the Pi.

Exempt (decorated with ``login_not_required``): the login/logout views and the
emergency stop, which must never be blocked by a login.
"""

from django.contrib.auth.middleware import LoginRequiredMiddleware
from django.http import JsonResponse


def _wants_json(request):
    return (
        request.headers.get('X-Requested-With') == 'XMLHttpRequest'
        or 'application/json' in request.headers.get('Accept', '')
        or 'text/event-stream' in request.headers.get('Accept', '')
        or request.content_type == 'application/json'
    )


class OperatorLoginRequiredMiddleware(LoginRequiredMiddleware):
    """Django's LoginRequiredMiddleware, but API / SSE calls get a 401 JSON
    answer instead of a redirect to the login form (a fetch() that silently
    follows a redirect to an HTML page would look like a success)."""

    def handle_no_permission(self, request, view_func):
        if _wants_json(request):
            return JsonResponse(
                {'status': 'error', 'message': 'Login required', 'login_required': True},
                status=401)
        return super().handle_no_permission(request, view_func)
