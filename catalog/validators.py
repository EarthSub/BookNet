import re

from django.core.exceptions import ValidationError
from django.utils import timezone


def normalize_isbn(value):
    return re.sub(r'[\s-]', '', value or '').upper()


def _isbn10_is_valid(digits):
    if not re.fullmatch(r'\d{9}[\dX]', digits):
        return False
    total = sum((10 - index) * (10 if char == 'X' else int(char)) for index, char in enumerate(digits))
    return total % 11 == 0


def _isbn13_is_valid(digits):
    if not re.fullmatch(r'\d{13}', digits):
        return False
    total = sum(int(char) * (1 if index % 2 == 0 else 3) for index, char in enumerate(digits))
    return total % 10 == 0


def validate_isbn(value):
    digits = normalize_isbn(value)
    if len(digits) == 10 and _isbn10_is_valid(digits):
        return
    if len(digits) == 13 and _isbn13_is_valid(digits):
        return
    raise ValidationError('Enter a valid ISBN-10 or ISBN-13 (hyphens are allowed).', code='invalid_isbn')


def validate_publication_year(value):
    current_year = timezone.localdate().year
    if value > current_year:
        raise ValidationError(
            'The publication year cannot be later than %(year)s.',
            code='future_year',
            params={'year': current_year},
        )
