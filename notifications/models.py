from django.conf import settings
from django.db import models
from django.db.models import Q

from core.models import TimeStampedModel


class NotificationQuerySet(models.QuerySet):

    def for_user(self, user):
        return self.filter(user=user)

    def unread(self):
        return self.filter(is_read=False)

    def mark_all_read(self):
        return self.unread().update(is_read=True)


class Notification(TimeStampedModel):

    class Kind(models.TextChoices):
        WELCOME = 'welcome', 'Welcome'
        MEETING_REMINDER = 'meeting_reminder', 'Meeting reminder'
        POLL_CREATED = 'poll_created', 'New poll'
        DIGEST = 'digest', 'Weekly digest'

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='notifications')
    kind = models.CharField(max_length=20, choices=Kind.choices)
    title = models.CharField(max_length=150)
    message = models.TextField()
    url = models.CharField(max_length=200, blank=True)
    is_read = models.BooleanField(default=False)
    dedupe_key = models.CharField(max_length=120, blank=True)

    objects = NotificationQuerySet.as_manager()

    class Meta:
        ordering = ['-created_at', '-pk']
        indexes = [models.Index(fields=['user', 'is_read'], name='notification_user_read_idx')]
        constraints = [
            models.UniqueConstraint(
                fields=['user', 'dedupe_key'],
                condition=~Q(dedupe_key=''),
                name='notification_unique_dedupe_key_per_user',
            ),
        ]

    def __str__(self):
        return f'{self.title} -> {self.user}'


class TaskLog(models.Model):

    class Status(models.TextChoices):
        STARTED = 'started', 'Started'
        SUCCESS = 'success', 'Succeeded'
        RETRY = 'retry', 'Waiting for retry'
        FAILURE = 'failure', 'Failed'

    task_id = models.CharField(max_length=64, unique=True)
    name = models.CharField(max_length=120)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.STARTED)
    arguments = models.TextField(blank=True)
    result = models.TextField(blank=True)
    error = models.TextField(blank=True)
    retries = models.PositiveSmallIntegerField(default=0)
    started_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-started_at', '-pk']
        indexes = [models.Index(fields=['name', '-started_at'], name='tasklog_name_started_idx')]

    def __str__(self):
        return f'{self.name} [{self.get_status_display()}]'

    @property
    def duration(self):
        if self.finished_at is None:
            return None
        return self.finished_at - self.started_at
