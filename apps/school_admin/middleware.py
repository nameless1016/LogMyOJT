from django.http import HttpResponseNotFound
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
    """
    Redirect coordinators away from student-only GET pages to school_admin:dashboard,
    and return 404 for POST requests to student-only mutation endpoints.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, 'user', None)
        if is_coordinator(user):
            path = request.path_info
            if path == '/' or path.startswith(STUDENT_ONLY_PREFIXES):
                if request.method == 'POST':
                    return HttpResponseNotFound('Not found')
                return redirect('school_admin:dashboard')
        return self.get_response(request)
