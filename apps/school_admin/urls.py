from django.urls import path

from . import views, views_student

app_name = 'school_admin'

urlpatterns = [
    path('', views.dashboard_view, name='dashboard'),
    path('students/', views.students_view, name='students'),
    path('sections/', views.sections_view, name='sections'),
    path('student/join/', views_student.join_section_view, name='join'),
    path('student/leave/', views_student.leave_section_view, name='leave'),
    path('student/sharing/', views_student.toggle_sharing_view, name='sharing'),
]
