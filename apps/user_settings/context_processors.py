def dark_mode(request):
    """
    Exposes `is_dark_mode`, `user_time_format`, and `user_default_break`
    to all templates so any authenticated page inherits the user's preferences.
    """
    if request.user.is_authenticated:
        settings_obj = getattr(request.user, 'settings', None)
        if settings_obj is not None:
            return {
                'is_dark_mode': settings_obj.dark_mode,
                'user_time_format': settings_obj.time_format,
                'user_default_break': settings_obj.default_break_minutes,
            }
        try:
            from .models import UserSettings
            settings_obj, _ = UserSettings.objects.get_or_create(user=request.user)
            return {
                'is_dark_mode': settings_obj.dark_mode,
                'user_time_format': settings_obj.time_format,
                'user_default_break': settings_obj.default_break_minutes,
            }
        except Exception:
            return {
                'is_dark_mode': False,
                'user_time_format': '12h',
                'user_default_break': 0,
            }
    return {
        'is_dark_mode': False,
        'user_time_format': '12h',
        'user_default_break': 0,
    }
