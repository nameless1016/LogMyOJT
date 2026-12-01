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
]
