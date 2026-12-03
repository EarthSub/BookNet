from django.contrib import admin

from clubs.models import BookPoll, Club, Meeting, Membership, PollOption, Vote


class MembershipInline(admin.TabularInline):
    model = Membership
    extra = 0


@admin.register(Club)
class ClubAdmin(admin.ModelAdmin):
    list_display = ('name', 'owner', 'is_private', 'created_at')
    list_filter = ('is_private',)
    search_fields = ('name', 'owner__username')
    filter_horizontal = ('books',)
    inlines = [MembershipInline]
    list_select_related = ('owner',)


@admin.register(Meeting)
class MeetingAdmin(admin.ModelAdmin):
    list_display = ('title', 'club', 'starts_at', 'book')
    list_filter = ('club',)
    search_fields = ('title', 'club__name')
    list_select_related = ('club', 'book')


class PollOptionInline(admin.TabularInline):
    model = PollOption
    extra = 0


@admin.register(BookPoll)
class BookPollAdmin(admin.ModelAdmin):
    list_display = ('question', 'club', 'closes_at', 'is_closed')
    list_filter = ('is_closed', 'club')
    inlines = [PollOptionInline]
    list_select_related = ('club',)


@admin.register(Vote)
class VoteAdmin(admin.ModelAdmin):
    list_display = ('poll', 'option', 'user', 'created_at')
    list_select_related = ('poll', 'option', 'user')
