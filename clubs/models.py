from django.conf import settings
from django.db import models
from django.db.models import Count, Q
from django.urls import reverse
from django.utils import timezone

from catalog.models import Book
from core.models import TimeStampedModel
from core.validators import FileSizeValidator


class ClubQuerySet(models.QuerySet):

    def with_member_count(self):
        return self.annotate(
            member_count=Count(
                'memberships',
                filter=Q(memberships__status=Membership.Status.ACTIVE),
                distinct=True,
            )
        )

    def search(self, term):
        term = (term or '').strip()
        if not term:
            return self
        return self.filter(Q(name__icontains=term) | Q(description__icontains=term))

    def for_member(self, user):
        member_club_ids = Membership.objects.filter(
            user=user,
            status=Membership.Status.ACTIVE,
        ).values('club_id')
        return self.filter(pk__in=member_club_ids)


class Club(TimeStampedModel):

    name = models.CharField(
        max_length=100,
        unique=True,
        error_messages={'unique': 'A club with this name already exists.'},
    )
    description = models.TextField(blank=True)
    cover = models.ImageField(
        upload_to='clubs/',
        blank=True,
        validators=[FileSizeValidator(max_mb=3)],
    )
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='owned_clubs',
    )
    is_private = models.BooleanField(default=False)
    members = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        through='Membership',
        related_name='clubs',
    )
    books = models.ManyToManyField(Book, blank=True, related_name='clubs')

    objects = ClubQuerySet.as_manager()

    class Meta:
        ordering = ['name']
        indexes = [models.Index(fields=['name'], name='club_name_idx')]

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse('clubs:club-detail', kwargs={'pk': self.pk})

    def get_membership(self, user):
        if not getattr(user, 'is_authenticated', False):
            return None
        return self.memberships.filter(user=user).first()

    def is_active_member(self, user):
        membership = self.get_membership(user)
        return membership is not None and membership.is_active

    def can_be_managed_by(self, user, permission='clubs.change_club'):
        if not getattr(user, 'is_authenticated', False):
            return False
        return self.owner_id == user.pk or user.has_perm(permission)

    def can_be_viewed_by(self, user):
        if not self.is_private:
            return True
        if not getattr(user, 'is_authenticated', False):
            return False
        return self.can_be_managed_by(user) or self.is_active_member(user)


class Membership(models.Model):

    class Role(models.TextChoices):
        OWNER = 'owner', 'Owner'
        MEMBER = 'member', 'Member'

    class Status(models.TextChoices):
        ACTIVE = 'active', 'Active'
        PENDING = 'pending', 'Pending approval'

    club = models.ForeignKey(Club, on_delete=models.CASCADE, related_name='memberships')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='memberships')
    role = models.CharField(max_length=10, choices=Role.choices, default=Role.MEMBER)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.ACTIVE)
    joined_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ['joined_at']
        constraints = [
            models.UniqueConstraint(
                fields=['club', 'user'],
                name='unique_membership_per_club',
                violation_error_message='You already belong to this club.',
            ),
        ]

    def __str__(self):
        return f'{self.user} in {self.club} ({self.get_status_display()})'

    @property
    def is_active(self):
        return self.status == self.Status.ACTIVE

    @property
    def is_owner(self):
        return self.role == self.Role.OWNER

    def approve(self):
        self.status = self.Status.ACTIVE
        self.joined_at = timezone.now()
        self.save(update_fields=['status', 'joined_at'])


class MeetingQuerySet(models.QuerySet):

    def upcoming(self):
        return self.filter(starts_at__gte=timezone.now()).order_by('starts_at')

    def past(self):
        return self.filter(starts_at__lt=timezone.now()).order_by('-starts_at')


class Meeting(TimeStampedModel):

    club = models.ForeignKey(Club, on_delete=models.CASCADE, related_name='meetings')
    book = models.ForeignKey(Book, on_delete=models.SET_NULL, null=True, blank=True, related_name='meetings')
    title = models.CharField(max_length=150)
    starts_at = models.DateTimeField()
    location = models.CharField(max_length=200, blank=True)
    online_link = models.URLField(blank=True)
    description = models.TextField(blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='created_meetings',
    )

    objects = MeetingQuerySet.as_manager()

    class Meta:
        ordering = ['starts_at']
        indexes = [models.Index(fields=['starts_at'], name='meeting_starts_at_idx')]
        constraints = [
            models.CheckConstraint(
                condition=Q(location__gt='') | Q(online_link__gt=''),
                name='meeting_has_place',
                violation_error_message='Add a location, an online link, or both.',
            ),
        ]

    def __str__(self):
        return f'{self.title} ({self.club})'

    def get_absolute_url(self):
        return reverse('clubs:meeting-detail', kwargs={'pk': self.pk})

    @property
    def is_upcoming(self):
        return self.starts_at >= timezone.now()


class BookPollQuerySet(models.QuerySet):

    def open(self):
        return self.filter(is_closed=False, closes_at__gt=timezone.now())


class BookPoll(TimeStampedModel):

    club = models.ForeignKey(Club, on_delete=models.CASCADE, related_name='polls')
    question = models.CharField(max_length=200)
    closes_at = models.DateTimeField()
    is_closed = models.BooleanField(default=False)
    books = models.ManyToManyField(Book, through='PollOption', related_name='polls')
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='created_polls',
    )

    objects = BookPollQuerySet.as_manager()

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return self.question

    def get_absolute_url(self):
        return reverse('clubs:poll-detail', kwargs={'pk': self.pk})

    @property
    def is_open(self):
        return not self.is_closed and self.closes_at > timezone.now()

    @property
    def total_votes(self):
        return self.votes.count()

    def close(self):
        if not self.is_closed:
            self.is_closed = True
            self.save(update_fields=['is_closed', 'updated_at'])

    def results(self):
        return (
            self.poll_options.select_related('book')
            .annotate(vote_count=Count('votes'))
            .order_by('-vote_count', 'pk')
        )

    def winner(self):
        first = self.results().first()
        if first is not None and first.vote_count > 0:
            return first
        return None


class PollOption(models.Model):

    poll = models.ForeignKey(BookPoll, on_delete=models.CASCADE, related_name='poll_options')
    book = models.ForeignKey(Book, on_delete=models.CASCADE, related_name='poll_options')

    class Meta:
        ordering = ['pk']
        constraints = [
            models.UniqueConstraint(
                fields=['poll', 'book'],
                name='unique_book_per_poll',
                violation_error_message='This book is already an option in the poll.',
            ),
        ]

    def __str__(self):
        return f'{self.book} in "{self.poll}"'


class Vote(TimeStampedModel):

    poll = models.ForeignKey(BookPoll, on_delete=models.CASCADE, related_name='votes')
    option = models.ForeignKey(PollOption, on_delete=models.CASCADE, related_name='votes')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='votes')

    class Meta:
        ordering = ['created_at']
        constraints = [
            models.UniqueConstraint(
                fields=['poll', 'user'],
                name='one_vote_per_user_per_poll',
                violation_error_message='You have already voted in this poll.',
            ),
        ]

    def __str__(self):
        return f'{self.user} voted for {self.option}'

    def save(self, *args, **kwargs):
        self.poll_id = self.option.poll_id
        super().save(*args, **kwargs)
