import logging
from datetime import timedelta

from celery import Task, shared_task
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.mail import EmailMessage
from django.urls import reverse
from django.utils import timezone

from catalog.models import Book
from clubs.models import BookPoll, Meeting, Membership
from contact.models import ContactMessage
from notifications.models import Notification, TaskLog
from notifications.services import notify
from reviews.models import Review

logger = logging.getLogger(__name__)

DIGEST_BOOKS = 5
TASK_LOG_RETENTION_DAYS = 30


class LoggedTask(Task):
    abstract = True
    autoretry_for = (Exception,)
    retry_backoff = 30
    retry_backoff_max = 600
    retry_jitter = True
    max_retries = 3

    def before_start(self, task_id, args, kwargs):
        TaskLog.objects.update_or_create(
            task_id=task_id,
            defaults={
                'name': self.name,
                'status': TaskLog.Status.STARTED,
                'arguments': repr((args, kwargs)),
                'finished_at': None,
            },
        )

    def on_success(self, retval, task_id, args, kwargs):
        TaskLog.objects.filter(task_id=task_id).update(
            status=TaskLog.Status.SUCCESS,
            result=str(retval)[:500],
            error='',
            finished_at=timezone.now(),
        )

    def on_retry(self, exc, task_id, args, kwargs, einfo):
        TaskLog.objects.filter(task_id=task_id).update(
            status=TaskLog.Status.RETRY,
            error=str(exc)[:500],
            retries=self.request.retries + 1,
        )

    def on_failure(self, exc, task_id, args, kwargs, einfo):
        TaskLog.objects.filter(task_id=task_id).update(
            status=TaskLog.Status.FAILURE,
            error=str(exc)[:500],
            retries=self.request.retries,
            finished_at=timezone.now(),
        )


def logged_task(**options):
    return shared_task(base=LoggedTask, bind=True, **options)


@logged_task(name='notifications.send_welcome_email')
def send_welcome_email(self, user_id):
    user = get_user_model().objects.get(pk=user_id)
    delivered = notify(
        user,
        Notification.Kind.WELCOME,
        'Welcome to BookNet!',
        'Your account is ready. Browse the catalog, add books to your library, review what you read '
        'and join a reading club.',
        url=reverse('catalog:book-list'),
        dedupe_key='welcome',
    )
    return f'welcome sent via {delivered}' if delivered else 'welcome already sent'


@logged_task(name='notifications.send_contact_email')
def send_contact_email(self, message_id):
    contact_message = ContactMessage.objects.get(pk=message_id)
    EmailMessage(
        subject=f'[BookNet contact] {contact_message.subject}',
        body=(
            f'From: {contact_message.name} <{contact_message.email}>\n'
            f'Topic: {contact_message.get_topic_display()}\n\n'
            f'{contact_message.message}'
        ),
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=[settings.CONTACT_RECIPIENT],
        reply_to=[contact_message.email],
    ).send()
    return f'contact message {message_id} forwarded'


@logged_task(name='notifications.notify_poll_created')
def notify_poll_created(self, poll_id):
    poll = BookPoll.objects.select_related('club', 'created_by').get(pk=poll_id)
    recipients = (
        Membership.objects.filter(club=poll.club, status=Membership.Status.ACTIVE)
        .exclude(user_id=poll.created_by_id)
        .select_related('user')
    )
    sent = 0
    for membership in recipients:
        delivered = notify(
            membership.user,
            Notification.Kind.POLL_CREATED,
            f'New poll in {poll.club.name}',
            f'"{poll.question}" is open for voting until {timezone.localtime(poll.closes_at):%b %d, %H:%M}.',
            url=poll.get_absolute_url(),
            dedupe_key=f'poll-{poll.pk}-created',
        )
        sent += bool(delivered)
    return f'{sent} members notified'


@logged_task(name='notifications.send_meeting_reminders')
def send_meeting_reminders(self, hours_ahead=24):
    now = timezone.now()
    meetings = Meeting.objects.filter(
        starts_at__gt=now,
        starts_at__lte=now + timedelta(hours=hours_ahead),
    ).select_related('club')
    reminders = 0
    for meeting in meetings:
        members = Membership.objects.filter(club=meeting.club, status=Membership.Status.ACTIVE).select_related('user')
        for membership in members:
            delivered = notify(
                membership.user,
                Notification.Kind.MEETING_REMINDER,
                f'Reminder: {meeting.title}',
                f'{meeting.club.name} meets on {timezone.localtime(meeting.starts_at):%A, %b %d at %H:%M}'
                f'{f" in {meeting.location}" if meeting.location else ""}.',
                url=meeting.get_absolute_url(),
                dedupe_key=f'meeting-{meeting.pk}-reminder',
            )
            reminders += bool(delivered)
    return f'{reminders} reminders sent'


@logged_task(name='notifications.deliver_digest')
def deliver_digest(self, user_id, week_key, book_ids):
    user = get_user_model().objects.get(pk=user_id)
    books = {book.pk: book for book in Book.objects.filter(pk__in=book_ids)}
    lines = [
        f'{position}. {books[pk].title} - {books[pk].average_rating:.1f}/5 ({books[pk].ratings_count} reviews)'
        for position, pk in enumerate(book_ids, start=1)
        if pk in books
    ]
    delivered = notify(
        user,
        Notification.Kind.DIGEST,
        'Your weekly BookNet digest',
        'Top rated books right now:\n' + '\n'.join(lines),
        url=reverse('catalog:book-list'),
        dedupe_key=f'digest-{week_key}',
    )
    return f'digest delivered via {delivered}' if delivered else 'digest already delivered'


@logged_task(name='notifications.send_weekly_digest')
def send_weekly_digest(self):
    top_books = list(
        Book.objects.filter(ratings_count__gt=0)
        .order_by('-average_rating', '-ratings_count', 'title')
        .values_list('pk', flat=True)[:DIGEST_BOOKS]
    )
    if not top_books:
        return 'no rated books yet, digest skipped'
    year, week, _ = timezone.now().isocalendar()
    week_key = f'{year}-w{week:02d}'
    user_ids = list(get_user_model().objects.filter(is_active=True).values_list('pk', flat=True))
    for user_id in user_ids:
        deliver_digest.delay(user_id, week_key, top_books)
    return f'digest queued for {len(user_ids)} users'


@logged_task(name='notifications.purge_old_task_logs')
def purge_old_task_logs(self, days=TASK_LOG_RETENTION_DAYS):
    cutoff = timezone.now() - timedelta(days=days)
    deleted, _ = TaskLog.objects.filter(started_at__lt=cutoff).delete()
    return f'{deleted} old task logs deleted'
