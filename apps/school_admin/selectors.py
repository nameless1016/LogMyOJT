from apps.user_profile.models import Profile


def students_visible_to(coordinator):
    """
    Single source of truth for coordinator visibility:
    Profile rows where section__coordinator == coordinator AND share_with_school == True.
    """
    return (
        Profile.objects
        .select_related('user', 'section')
        .filter(
            section__coordinator=coordinator,
            share_with_school=True,
        )
        .order_by('user__last_name', 'user__first_name', 'user__username')
    )
