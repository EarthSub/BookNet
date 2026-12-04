from django.conf import settings
from django.db import models
from django.db.models import Count, Q
from django.urls import reverse

from core.models import TimeStampedModel


class ReadingListQuerySet(models.QuerySet):

    def with_related(self):
        return self.select_related('book').prefetch_related('book__authors')

    def for_user(self, user):
        return self.filter(user=user)

    def with_status(self, status):
        return self.filter(status=status)

    def status_counts(self):
        counts = dict(self.values_list('status').annotate(total=Count('pk')).order_by())
        return {value: counts.get(value, 0) for value, _ in ReadingListEntry.Status.choices}


class ReadingListEntry(TimeStampedModel):

    class Status(models.TextChoices):
        WANT_TO_READ = 'want', 'Want to read'
        READING = 'reading', 'Currently reading'
        READ = 'read', 'Read'

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='reading_list')
    book = models.ForeignKey('catalog.Book', on_delete=models.CASCADE, related_name='reading_entries')
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.WANT_TO_READ)
    finished_on = models.DateField(null=True, blank=True)
    note = models.CharField(max_length=200, blank=True)

    objects = ReadingListQuerySet.as_manager()

    class Meta:
        ordering = ['-updated_at', '-pk']
        verbose_name = 'reading list entry'
        verbose_name_plural = 'reading list entries'
        indexes = [
            models.Index(fields=['user', 'status'], name='library_user_status_idx'),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=['user', 'book'],
                name='library_one_entry_per_user_and_book',
                violation_error_message='This book is already in your library.',
            ),
            models.CheckConstraint(
                condition=Q(status='read') | Q(finished_on__isnull=True),
                name='library_finish_date_only_when_read',
                violation_error_message='Only books marked as read can have a finish date.',
            ),
        ]

    def __str__(self):
        return f'{self.book} ({self.get_status_display()})'

    def get_absolute_url(self):
        return reverse('library:my-library')

    @property
    def is_read(self):
        return self.status == self.Status.READ
