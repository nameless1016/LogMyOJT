from django.shortcuts import redirect

from .permissions import is_coordinator

STUDENT_ONLY_PREFIXES = (
    '/placement/',
    '/logs/',
    '/reminders/',
    '/summary/',
    '/reports/',
)


class CoordinatorRedirectMiddleware:
    """Redirect authenticated coordinators away from student-only pages to school_admin:dashboard."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, 'user', None)
        if is_coordinator(user):
            path = request.path_info
            if path == '/' or path.startswith(STUDENT_ONLY_PREFIXES):
                return redirect('school_admin:dashboard')
        return self.get_response(request)
