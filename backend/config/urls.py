from django.contrib import admin
from django.conf import settings
from django.http import JsonResponse
from django.urls import include, path


def healthcheck(request):
    return JsonResponse({"status": "ok"})

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/health/', healthcheck),
    path('api/', include('accounts.urls')),
    path('api/', include('sessions_app.urls')),
    path('api/bookings/', include('bookings.urls')),
]

if settings.DEBUG:
    from bookings.dev_views import seed_race_demo
    urlpatterns.append(path('api/_dev/seed-race-demo/', seed_race_demo))
