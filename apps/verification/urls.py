from django.urls import path
from . import views

app_name = 'verification'

urlpatterns = [
    path('verification/request/<int:pk>/', views.request_view, name='request'),
    path('verification/resend/<int:pk>/', views.resend_view, name='resend'),
    path('verification/cancel/<int:pk>/', views.cancel_view, name='cancel'),
    path('verification/bulk/', views.bulk_view, name='bulk'),
    path('verify/<str:token>/', views.review_view, name='review'),
    path('verify/<str:token>/decision/', views.decide_view, name='decide'),
    path('supervisor/access/<str:signed_token>/', views.portal_access_view, name='portal_access'),
    path('supervisor/', views.portal_view, name='portal'),
    path('supervisor/decide/', views.portal_decide_view, name='portal_decide'),
    path('supervisor/history/', views.portal_history_view, name='portal_history'),
    path('supervisor/logout/', views.portal_logout_view, name='portal_logout'),
]
