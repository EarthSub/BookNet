from django import template

from library.models import ReadingListEntry

register = template.Library()

BADGE_CLASSES = {
    ReadingListEntry.Status.WANT_TO_READ: 'text-bg-secondary',
    ReadingListEntry.Status.READING: 'text-bg-warning',
    ReadingListEntry.Status.READ: 'text-bg-success',
}


@register.filter
def status_badge(status):
    return BADGE_CLASSES.get(status, 'text-bg-light')


@register.inclusion_tag('library/_library_box.html', takes_context=True)
def library_box(context, book):
    user = context.get('user')
    entry = None
    if user is not None and user.is_authenticated:
        entry = ReadingListEntry.objects.filter(user=user, book=book).first()
    return {
        'book': book,
        'entry': entry,
        'user': user,
        'perms': context.get('perms'),
        'statuses': ReadingListEntry.Status,
        'request': context.get('request'),
    }
