from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path, re_path

from apps.home.views import healthz_view
from apps.user_profile.views import protected_media_view

urlpatterns = [
    path('admin/', admin.site.urls),
    path('healthz/', healthz_view, name='healthz'),
    path('login/', include('apps.login.urls')),
    path('register/', include('apps.register.urls')),
    path('profile/', include('apps.user_profile.urls')),
    path('settings/', include('apps.user_settings.urls')),
    path('placement/', include('apps.placement.urls')),
    path('logs/', include('apps.time_log.urls')),
    path('reminders/', include('apps.reminders.urls')),
    path('summary/', include('apps.summary.urls')),
    path('reports/', include('apps.reports.urls')),
    path('school/', include('apps.school_admin.urls')),
    path('', include('apps.verification.urls')),
    path('', include('apps.home.urls')),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
else:
    # Serve media via protected view with traversal checks in production environments without S3/Supabase Storage
    media_url_prefix = settings.MEDIA_URL.lstrip('/')
    urlpatterns += [
        re_path(rf'^{media_url_prefix}(?P<path>.*)$', protected_media_view, name='protected_media'),
    ]
