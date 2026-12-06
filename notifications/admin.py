from django.contrib import admin

from notifications.models import Notification, TaskLog


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ('title', 'user', 'kind', 'is_read', 'created_at')
    list_filter = ('kind', 'is_read')
    search_fields = ('title', 'user__username', 'message')
    list_select_related = ('user',)
    readonly_fields = ('created_at', 'updated_at')


@admin.register(TaskLog)
class TaskLogAdmin(admin.ModelAdmin):
    list_display = ('name', 'status', 'retries', 'started_at', 'finished_at')
    list_filter = ('status', 'name')
    search_fields = ('name', 'task_id', 'error')
    readonly_fields = [field.name for field in TaskLog._meta.fields]

    def has_add_permission(self, request):
        return False
