from django.urls import path

from .views import delete_account_view, export_data_view, settings_view

app_name = 'user_settings'

urlpatterns = [
    path('', settings_view, name='settings'),
    path('export-data/', export_data_view, name='export_data'),
    path('delete-account/', delete_account_view, name='delete_account'),
]
