from django.urls import path
from . import views

app_name = 'summary'

urlpatterns = [
    path('', views.summary_view, name='index'),
    path('export.csv', views.export_csv_view, name='export_csv'),
]
