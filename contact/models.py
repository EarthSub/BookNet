from django.conf import settings
from django.core.validators import MinLengthValidator
from django.db import models

from core.models import TimeStampedModel


class ContactMessage(TimeStampedModel):

    MIN_MESSAGE_LENGTH = 10

    class Topic(models.TextChoices):
        QUESTION = 'question', 'Question'
        BUG = 'bug', 'Problem or bug'
        SUGGESTION = 'suggestion', 'Suggestion'
        OTHER = 'other', 'Something else'

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='contact_messages',
    )
    name = models.CharField(max_length=80)
    email = models.EmailField()
    topic = models.CharField(max_length=12, choices=Topic.choices, default=Topic.QUESTION)
    subject = models.CharField(max_length=120)
    message = models.TextField(validators=[MinLengthValidator(MIN_MESSAGE_LENGTH)])
    is_handled = models.BooleanField(default=False)

    class Meta:
        ordering = ['-created_at', '-pk']
        indexes = [
            models.Index(fields=['email', '-created_at'], name='contact_email_created_idx'),
        ]

    def __str__(self):
        return f'{self.subject} ({self.email})'
