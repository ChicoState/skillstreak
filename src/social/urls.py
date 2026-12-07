"""Routes for the authenticated Social tab."""

from django.urls import path

from . import views

app_name = "social"
urlpatterns = [
    path("", views.index, name="index"),
    path("requests/send/<int:target_id>/", views.send, name="send"),
    path("requests/<int:friendship_id>/accept/", views.accept, name="accept"),
    path("requests/<int:friendship_id>/decline/", views.decline, name="decline"),
    path("friends/<int:friendship_id>/remove/", views.unfriend, name="unfriend"),
]
