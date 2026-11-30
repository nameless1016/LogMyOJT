from django.urls import path
from . import views

app_name = 'time_log'

urlpatterns = [
    path('', views.log_history, name='history'),
    path('insights/', views.insights, name='insights'),
    path('new/', views.log_create, name='create'),
    path('<int:pk>/edit/', views.log_edit, name='edit'),
    path('<int:pk>/delete/', views.log_delete, name='delete'),
    path('clock-in/', views.clock_in_view, name='clock_in'),
    path('clock-out/', views.clock_out_view, name='clock_out'),
]
