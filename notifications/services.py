from django.db import transaction

from notifications.channels import CHANNELS, CHANNELS_BY_KIND, OutgoingNotification


def notify(user, kind, title, body, url='', dedupe_key=''):
    notification = OutgoingNotification(
        user=user, kind=kind, title=title, body=body, url=url, dedupe_key=dedupe_key,
    )
    delivered = []
    with transaction.atomic():
        for channel_name in CHANNELS_BY_KIND[kind]:
            if not CHANNELS[channel_name].deliver(notification):
                if channel_name == 'in_app' and dedupe_key:
                    return []
                continue
            delivered.append(channel_name)
    return delivered
