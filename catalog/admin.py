from django.contrib import admin

from catalog.models import Author, Book, Genre


@admin.register(Genre)
class GenreAdmin(admin.ModelAdmin):
    list_display = ('name', 'description')
    search_fields = ('name',)


@admin.register(Author)
class AuthorAdmin(admin.ModelAdmin):
    list_display = ('name', 'birth_date', 'created_at')
    search_fields = ('name',)
    list_filter = ('created_at',)


@admin.register(Book)
class BookAdmin(admin.ModelAdmin):
    list_display = ('title', 'publication_year', 'pages', 'isbn', 'average_rating', 'created_by')
    list_filter = ('genres', 'publication_year')
    search_fields = ('title', 'isbn', 'authors__name')
    filter_horizontal = ('authors', 'genres')
    readonly_fields = ('average_rating', 'ratings_count', 'created_at', 'updated_at')
    list_select_related = ('created_by',)
