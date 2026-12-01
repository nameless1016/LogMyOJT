from django.urls import path

from . import views, views_student

app_name = 'school_admin'

urlpatterns = [
    path('', views.dashboard_view, name='dashboard'),
    path('students/', views.students_view, name='students'),
    path('students/export.csv', views.students_export_view, name='students_export'),
    path('students/<int:profile_id>/', views.student_detail_view, name='student_detail'),
    path('students/<int:profile_id>/report/', views.student_report_view, name='student_report'),
    path('sections/', views.sections_view, name='sections'),
    path('sections/<int:pk>/', views.section_detail_view, name='section_detail'),
    path('sections/<int:pk>/regenerate/', views.section_regenerate_view, name='section_regenerate'),
    path('sections/<int:pk>/toggle/', views.section_toggle_view, name='section_toggle'),
    path('student/join/', views_student.join_section_view, name='join'),
    path('student/leave/', views_student.leave_section_view, name='leave'),
    path('student/sharing/', views_student.toggle_sharing_view, name='sharing'),
]
