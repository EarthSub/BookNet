from django import template

from clubs.models import Club
from core.cache import cached_list

register = template.Library()


@register.filter
def percent_of(value, total):
    try:
        value = int(value)
        total = int(total)
    except (TypeError, ValueError):
        return 0
    if total <= 0:
        return 0
    return round(value * 100 / total)


@register.filter
def initial_letter(value):
    text = str(value or '').strip()
    return text[:1].upper() or '?'


@register.inclusion_tag('clubs/_latest_clubs.html')
def latest_clubs(count=3):
    clubs = cached_list(
        f'latest-clubs:{count}',
        lambda: Club.objects.with_member_count().select_related('owner').filter(is_private=False).order_by('-created_at')[:count],
    )
    return {'clubs': clubs}
