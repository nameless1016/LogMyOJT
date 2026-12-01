from functools import wraps

from django.conf import settings
from django.http import Http404
from django.shortcuts import redirect
from django.urls import reverse


def is_coordinator(user):
    """Return True iff user is authenticated and has profile.role == 'coordinator'."""
    if user is None or not user.is_authenticated:
        return False
    profile = getattr(user, 'profile', None)
    return profile is not None and profile.role == 'coordinator'


def coordinator_required(view_func):
    """
    Require an authenticated coordinator.
    Anonymous users redirect to login; authenticated non-coordinators get 404.
    """
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect(f"{reverse(settings.LOGIN_URL)}?next={request.path}")
        if not is_coordinator(request.user):
            raise Http404('Not found')
        return view_func(request, *args, **kwargs)
    return _wrapped
