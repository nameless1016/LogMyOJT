from django import template

register = template.Library()


@register.filter
def format_user_time(value, time_format='12h'):
    """Format a datetime.time or datetime using the user's 12h/24h preference."""
    if value is None:
        return ''
    if time_format == '24h':
        return value.strftime('%H:%M')
    return value.strftime('%I:%M %p')
