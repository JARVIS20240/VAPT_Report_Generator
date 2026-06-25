"""Stores the current request in thread-local so audit signal handlers can
resolve `request.user` lazily — DRF JWT auth runs inside the view, so reading
`request.user` at middleware-entry time gives AnonymousUser."""
from __future__ import annotations

import threading

_state = threading.local()


def get_current_actor():
    request = getattr(_state, "request", None)
    if request is None:
        return None
    user = getattr(request, "user", None)
    if user is None or not getattr(user, "is_authenticated", False):
        return None
    return user


class CurrentUserMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        _state.request = request
        try:
            return self.get_response(request)
        finally:
            _state.request = None
