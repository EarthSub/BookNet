
from django.contrib.auth.models import Group, Permission

MEMBERS = 'Members'
MODERATORS = 'Moderators'
LIBRARIANS = 'Librarians'

MEMBER_PERMISSIONS = [
    'accounts.view_profile',
    'catalog.add_book',
    'catalog.add_author',
    'reviews.add_review',
    'library.add_readinglistentry',
    'library.add_readingchallenge',
    'clubs.add_club',
    'clubs.add_meeting',
    'clubs.add_bookpoll',
    'clubs.add_vote',
]

# Moderators keep the community clean: they edit and delete other people's content.
MODERATOR_PERMISSIONS = MEMBER_PERMISSIONS + [
    'accounts.view_appuser',
    'accounts.change_profile',
    'reviews.change_review',
    'reviews.delete_review',
    'clubs.change_club',
    'clubs.delete_club',
    'clubs.change_meeting',
    'clubs.delete_meeting',
]

# Librarians curate the catalogue.
LIBRARIAN_PERMISSIONS = MEMBER_PERMISSIONS + [
    'catalog.change_book',
    'catalog.delete_book',
    'catalog.change_author',
    'catalog.delete_author',
    'catalog.add_genre',
    'catalog.change_genre',
    'catalog.delete_genre',
]

GROUP_PERMISSIONS = {
    MEMBERS: MEMBER_PERMISSIONS,
    MODERATORS: MODERATOR_PERMISSIONS,
    LIBRARIANS: LIBRARIAN_PERMISSIONS,
}


def sync_groups(**kwargs):
    """Create the groups and attach every permission that currently exists."""
    for group_name, permission_names in GROUP_PERMISSIONS.items():
        group, _ = Group.objects.get_or_create(name=group_name)
        permissions = []
        for name in permission_names:
            app_label, codename = name.split('.')
            permission = Permission.objects.filter(
                content_type__app_label=app_label, codename=codename
            ).first()
            if permission is not None:
                permissions.append(permission)
        if permissions:
            group.permissions.add(*permissions)
