from django.contrib import admin

from contact.models import ContactMessage


@admin.register(ContactMessage)
class ContactMessageAdmin(admin.ModelAdmin):
    list_display = ('subject', 'name', 'email', 'topic', 'is_handled', 'created_at')
    list_filter = ('is_handled', 'topic')
    search_fields = ('subject', 'name', 'email', 'message')
    readonly_fields = ('user', 'created_at', 'updated_at')
    actions = ['mark_handled']

    @admin.action(description='Mark selected messages as handled')
    def mark_handled(self, request, queryset):
        updated = queryset.update(is_handled=True)
        self.message_user(request, f'{updated} message(s) marked as handled.')
