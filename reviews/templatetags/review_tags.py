from django import template

from reviews.models import Review

register = template.Library()


@register.inclusion_tag('reviews/_book_reviews.html', takes_context=True)
def book_reviews(context, book, count=3):
    user = context.get('user')
    reviews = list(Review.objects.with_related().for_book(book)[:count])
    own_review = None
    if user is not None and user.is_authenticated:
        own_review = Review.objects.filter(book=book, author=user).first()
    return {
        'book': book,
        'reviews': reviews,
        'own_review': own_review,
        'rating_breakdown': Review.objects.for_book(book).rating_breakdown(),
        'user': user,
        'perms': context.get('perms'),
        'request': context.get('request'),
    }


@register.inclusion_tag('reviews/_user_reviews.html')
def user_reviews(profile_user, count=3):
    reviews = Review.objects.with_related().filter(author=profile_user)
    return {
        'profile_user': profile_user,
        'reviews': list(reviews[:count]),
        'total': reviews.count(),
    }


@register.filter
def percent_of_reviews(count, total):
    try:
        return round(int(count) * 100 / int(total))
    except (TypeError, ValueError, ZeroDivisionError):
        return 0
