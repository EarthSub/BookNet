from django.contrib import admin

from library.models import ReadingListEntry


@admin.register(ReadingListEntry)
class ReadingListEntryAdmin(admin.ModelAdmin):
    list_display = ('user', 'book', 'status', 'finished_on', 'updated_at')
    list_filter = ('status',)
    search_fields = ('user__username', 'book__title')
    list_select_related = ('user', 'book')
    readonly_fields = ('created_at', 'updated_at')
