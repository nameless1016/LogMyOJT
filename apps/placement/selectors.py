from .models import OJTPlacement


def placements_for_user(user):
    """Return all OJT placements owned by the user, newest first."""
    return OJTPlacement.objects.filter(user=user).order_by('-created_at', '-id')
