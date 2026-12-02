"""Template context for authenticated cosmetic presentation."""

from .services import active_theme_for_user


def active_theme(request):
    """Expose the user's resolved theme to signed-in templates."""
    if not request.user.is_authenticated:
        return {}
    return {"active_theme": active_theme_for_user(request.user)}
