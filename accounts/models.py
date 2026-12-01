from django.contrib.auth.models import AbstractUser
from django.conf import settings
from django.db import models
from django.urls import reverse
from django.utils import timezone

from core.models import TimeStampedModel
from core.validators import FileSizeValidator, validate_not_in_future


class AppUser(AbstractUser):

    email = models.EmailField(
        'email address',
        unique=True,
        error_messages={'unique': 'A user with that email address already exists.'},
    )

    REQUIRED_FIELDS = ['email']

    class Meta:
        ordering = ['username']
        verbose_name = 'user'
        verbose_name_plural = 'users'

    def save(self, *args, **kwargs):
        if self.email:
            self.email = self.email.strip().lower()
        super().save(*args, **kwargs)

    @property
    def display_name(self):
        return self.get_full_name() or self.username

    def get_absolute_url(self):
        return reverse('accounts:profile-detail', kwargs={'username': self.username})


def avatar_upload_path(instance, filename):
    return f'avatars/user_{instance.user_id}/{filename}'


class Profile(TimeStampedModel):

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='profile',
    )
    avatar = models.ImageField(
        upload_to=avatar_upload_path,
        blank=True,
        validators=[FileSizeValidator(max_mb=2)],
        help_text='JPEG or PNG image, up to 2 MB.',
    )
    bio = models.TextField(max_length=500, blank=True, help_text='Tell other readers about yourself (max 500 characters).')
    city = models.CharField(max_length=80, blank=True)
    favorite_genre = models.CharField(max_length=60, blank=True)
    birth_date = models.DateField(null=True, blank=True, validators=[validate_not_in_future])

    class Meta:
        ordering = ['user__username']

    def __str__(self):
        return f'Profile of {self.user.username}'

    @property
    def age(self):
        if not self.birth_date:
            return None
        today = timezone.localdate()
        had_birthday = (today.month, today.day) >= (self.birth_date.month, self.birth_date.day)
        return today.year - self.birth_date.year - (0 if had_birthday else 1)

    def get_absolute_url(self):
        return self.user.get_absolute_url()
