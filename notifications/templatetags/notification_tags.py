from django import template

from notifications.models import Notification

register = template.Library()


@register.inclusion_tag('notifications/_bell.html', takes_context=True)
def notification_bell(context):
    user = context.get('user')
    unread = 0
    if user is not None and user.is_authenticated:
        unread = Notification.objects.for_user(user).unread().count()
    return {'unread_count': unread}
