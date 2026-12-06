from abc import ABC, abstractmethod
from dataclasses import dataclass

from django.conf import settings
from django.core.mail import EmailMessage

from notifications.models import Notification


@dataclass(frozen=True)
class OutgoingNotification:
    user: object
    kind: str
    title: str
    body: str
    url: str = ''
    dedupe_key: str = ''


class Channel(ABC):
    name = ''

    @abstractmethod
    def deliver(self, notification):
        raise NotImplementedError


class InAppChannel(Channel):
    name = 'in_app'

    def deliver(self, notification):
        if notification.dedupe_key and Notification.objects.filter(
            user=notification.user, dedupe_key=notification.dedupe_key
        ).exists():
            return False
        Notification.objects.create(
            user=notification.user,
            kind=notification.kind,
            title=notification.title,
            message=notification.body,
            url=notification.url,
            dedupe_key=notification.dedupe_key,
        )
        return True


class EmailChannel(Channel):
    name = 'email'

    def deliver(self, notification):
        email = getattr(notification.user, 'email', '')
        if not email:
            return False
        link = f'\n\n{settings.SITE_URL}{notification.url}' if notification.url else ''
        EmailMessage(
            subject=f'[BookNet] {notification.title}',
            body=f'Hi {notification.user.display_name},\n\n{notification.body}{link}\n\n-- The BookNet team',
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=[email],
        ).send()
        return True


CHANNELS = {channel.name: channel for channel in (InAppChannel(), EmailChannel())}

CHANNELS_BY_KIND = {
    Notification.Kind.WELCOME: ('in_app', 'email'),
    Notification.Kind.MEETING_REMINDER: ('in_app', 'email'),
    Notification.Kind.POLL_CREATED: ('in_app',),
    Notification.Kind.DIGEST: ('in_app', 'email'),
}
