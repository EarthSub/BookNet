from django.core.exceptions import ValidationError
from django.utils import timezone
from django.utils.deconstruct import deconstructible


@deconstructible
class FileSizeValidator:

    def __init__(self, max_mb=2):
        self.max_mb = max_mb

    @property
    def max_bytes(self):
        return int(self.max_mb * 1024 * 1024)

    def __call__(self, value):
        if value.size > self.max_bytes:
            raise ValidationError(
                'The file is too large (%(size).1f MB). The maximum allowed size is %(max)s MB.',
                code='file_too_large',
                params={'size': value.size / (1024 * 1024), 'max': self.max_mb},
            )

    def __eq__(self, other):
        return isinstance(other, FileSizeValidator) and self.max_mb == other.max_mb


def validate_not_in_future(value):
    if value > timezone.localdate():
        raise ValidationError('The date cannot be in the future.', code='future_date')


def validate_not_in_past(value):
    today = timezone.localdate()
    candidate = value.date() if hasattr(value, 'date') else value
    if candidate < today:
        raise ValidationError('The date cannot be in the past.', code='past_date')
