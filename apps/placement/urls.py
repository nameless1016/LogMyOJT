from django.urls import path

from . import views

app_name = 'placement'

urlpatterns = [
    path('', views.placement_view, name='placement'),
    path('save/', views.placement_save_view, name='save'),
    path('<int:pk>/edit/', views.placement_edit_view, name='edit'),
]
