from django import template

register = template.Library()


@register.filter
def has_group(user, group_name):
    if not getattr(user, 'is_authenticated', False):
        return False
    return user.groups.filter(name=group_name).exists()


@register.filter
def initials(value):
    parts = str(value or '').replace('_', ' ').replace('.', ' ').split()
    return ''.join(part[0] for part in parts[:2]).upper() or '?'


@register.simple_tag(takes_context=True)
def nav_active(context, *url_names):
    request = context.get('request')
    match = getattr(request, 'resolver_match', None)
    if match and match.view_name in url_names:
        return 'active'
    return ''


@register.simple_tag(takes_context=True)
def url_replace(context, **kwargs):
    query = context['request'].GET.copy()
    for key, value in kwargs.items():
        query[key] = value
    return query.urlencode()
