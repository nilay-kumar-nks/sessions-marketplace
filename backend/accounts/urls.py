from django.urls import path
from rest_framework_simplejwt.views import TokenRefreshView

from . import views

urlpatterns = [
    path("auth/<str:provider>/callback/", views.OAuthCallbackView.as_view(), name="oauth-callback"),
    path("auth/token/refresh/", TokenRefreshView.as_view(), name="token-refresh"),
    path("users/me/", views.MeView.as_view(), name="user-me"),
    path("users/me/become-creator/", views.become_creator, name="become-creator"),
]
