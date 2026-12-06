from django import template
from django.utils.html import format_html

from catalog.models import Book
from core.cache import cached_list

register = template.Library()

MINUTES_PER_PAGE = 2


@register.filter
def reading_time(pages):
    try:
        pages = int(pages)
    except (TypeError, ValueError):
        return ''
    if pages <= 0:
        return ''
    hours, minutes = divmod(pages * MINUTES_PER_PAGE, 60)
    if hours and minutes:
        return f'{hours} h {minutes} min'
    if hours:
        return f'{hours} h'
    return f'{minutes} min'


@register.simple_tag
def star_rating(value, max_stars=5):
    try:
        rating = float(value or 0)
    except (TypeError, ValueError):
        rating = 0.0
    rating = max(0.0, min(rating, float(max_stars)))
    filled = int(rating + 0.5)
    stars = '★' * filled + '☆' * (max_stars - filled)
    return format_html(
        '<span class="star-rating" title="{} out of {}" aria-label="Rated {} out of {}">{}</span>',
        f'{rating:.1f}', max_stars, f'{rating:.1f}', max_stars, stars,
    )


@register.inclusion_tag('catalog/_latest_books.html')
def latest_books(count=4):
    books = cached_list(f'latest-books:{count}', lambda: Book.objects.with_related().order_by('-created_at')[:count])
    return {'books': books}
