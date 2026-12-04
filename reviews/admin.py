from django.contrib import admin

from reviews.models import Review


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ('book', 'author', 'rating', 'created_at')
    list_filter = ('rating',)
    search_fields = ('book__title', 'author__username', 'title', 'text')
    list_select_related = ('book', 'author')
    readonly_fields = ('created_at', 'updated_at')
