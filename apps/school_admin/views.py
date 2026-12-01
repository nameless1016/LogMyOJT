from django.shortcuts import render

from .permissions import coordinator_required


@coordinator_required
def dashboard_view(request):
    """School admin overview placeholder (populated in A1+)."""
    profile = getattr(request.user, 'profile', None)
    return render(request, 'school_admin/dashboard.html', {
        'profile': profile,
        'active_tab': 'overview',
    })


@coordinator_required
def students_view(request):
    """School admin students list placeholder (populated in A2+)."""
    profile = getattr(request.user, 'profile', None)
    return render(request, 'school_admin/dashboard.html', {
        'profile': profile,
        'active_tab': 'students',
    })


@coordinator_required
def sections_view(request):
    """School admin sections list placeholder (populated in A1+)."""
    profile = getattr(request.user, 'profile', None)
    return render(request, 'school_admin/dashboard.html', {
        'profile': profile,
        'active_tab': 'sections',
    })
