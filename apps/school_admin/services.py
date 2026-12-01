from apps.user_profile.models import Profile


def set_coordinator_role(user, is_coord=True):
    """Promote or demote a user's profile role between 'coordinator' and 'student'."""
    profile, _ = Profile.objects.get_or_create(user=user)
    profile.role = 'coordinator' if is_coord else 'student'
    profile.save(update_fields=['role'])
    return profile
