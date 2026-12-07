"""Top-level URL configuration."""

from django.urls import include, path

from dashboard.views import preview
from tracking.views import (
    create_custom_skill,
    delete_custom_skill,
    edit_custom_skill,
    restore_custom_skill,
    toggle_completion,
    toggle_selection,
)
from wagers.views import cancel as cancel_wager
from wagers.views import create as create_wager

from .health import health_check

urlpatterns = [
    path("", include("accounts.urls")),
    path("shop/", include("cosmetics.urls")),
    path("", include("skills.urls")),
    path("profile/", include("profiles.urls")),
    path("social/", include("social.urls")),
    path("", preview, name="dashboard-preview"),
    path("skills/new/", create_custom_skill, name="create-custom-skill"),
    path("skills/<int:skill_id>/edit/", edit_custom_skill, name="edit-custom-skill"),
    path("skills/<int:skill_id>/delete/", delete_custom_skill, name="delete-custom-skill"),
    path("skills/<int:skill_id>/restore/", restore_custom_skill, name="restore-custom-skill"),
    path("skills/<int:skill_id>/selection", toggle_selection, name="toggle-selection"),
    path(
        "user-skills/<int:user_skill_id>/completion",
        toggle_completion,
        name="toggle-completion",
    ),
    path("user-skills/<int:user_skill_id>/wagers", create_wager, name="create-wager"),
    path("wagers/<int:wager_id>/cancel", cancel_wager, name="cancel-wager"),
    path("healthz", health_check, name="health-check"),
]
