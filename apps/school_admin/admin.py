from django.contrib import admin

from .models import Section


@admin.register(Section)
class SectionAdmin(admin.ModelAdmin):
    list_display = ('name', 'term', 'invite_code', 'coordinator', 'is_active', 'created_at')
    list_filter = ('is_active', 'term')
    search_fields = ('name', 'invite_code', 'coordinator__username')
