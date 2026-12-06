from decimal import ROUND_HALF_UP, Decimal

from django.db.models import Avg, Count

from catalog.models import Book
from core.cache import invalidate_home_cache


def refresh_book_rating(book_id):
    from reviews.models import Review

    summary = Review.objects.filter(book_id=book_id).aggregate(average=Avg('rating'), total=Count('pk'))
    average = summary['average']
    if average is None:
        rating = Decimal('0')
    else:
        rating = Decimal(str(average)).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
    Book.objects.filter(pk=book_id).update(average_rating=rating, ratings_count=summary['total'])
    invalidate_home_cache()
