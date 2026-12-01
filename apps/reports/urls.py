from django.urls import path
from . import views

app_name = 'reports'

urlpatterns = [
    path('', views.reports_index, name='index'),
    path('generate/', views.generate_report_view, name='generate'),
    path('<int:pk>/download/', views.download_report_view, name='download'),
]
