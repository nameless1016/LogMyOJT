from django.urls import path

from . import views

app_name = 'school_admin'

urlpatterns = [
    path('', views.dashboard_view, name='dashboard'),
    path('students/', views.students_view, name='students'),
    path('sections/', views.sections_view, name='sections'),
]
