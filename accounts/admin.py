from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from accounts.models import AppUser, Profile


class ProfileInline(admin.StackedInline):
    model = Profile
    can_delete = False
    extra = 0


@admin.register(AppUser)
class AppUserAdmin(UserAdmin):
    inlines = [ProfileInline]
    list_display = ('username', 'email', 'first_name', 'last_name', 'is_staff')
    search_fields = ('username', 'email', 'first_name', 'last_name')
    add_fieldsets = UserAdmin.add_fieldsets + (
        ('Contact', {'fields': ('email',)}),
    )


@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'city', 'favorite_genre', 'created_at')
    list_select_related = ('user',)
    search_fields = ('user__username', 'city', 'favorite_genre')
