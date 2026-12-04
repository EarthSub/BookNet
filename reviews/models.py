from django.conf import settings
from django.core.validators import MaxValueValidator, MinLengthValidator, MinValueValidator
from django.db import models
from django.db.models import Count, Q
from django.urls import reverse

from core.models import TimeStampedModel


class ReviewQuerySet(models.QuerySet):

    def with_related(self):
        return self.select_related('author', 'author__profile', 'book')

    def for_book(self, book):
        return self.filter(book=book)

    def rating_breakdown(self):
        counts = dict(self.values_list('rating').annotate(total=Count('pk')).order_by())
        return {stars: counts.get(stars, 0) for stars in range(5, 0, -1)}


class Review(TimeStampedModel):

    MIN_TEXT_LENGTH = 10

    book = models.ForeignKey('catalog.Book', on_delete=models.CASCADE, related_name='reviews')
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='reviews')
    rating = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(5)])
    title = models.CharField(max_length=120, blank=True)
    text = models.TextField(validators=[MinLengthValidator(MIN_TEXT_LENGTH)])

    objects = ReviewQuerySet.as_manager()

    class Meta:
        ordering = ['-created_at', '-pk']
        indexes = [
            models.Index(fields=['book', '-created_at'], name='review_book_created_idx'),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=['book', 'author'],
                name='review_one_per_user_and_book',
                violation_error_message='You have already reviewed this book.',
            ),
            models.CheckConstraint(
                condition=Q(rating__gte=1) & Q(rating__lte=5),
                name='review_rating_between_1_and_5',
                violation_error_message='The rating must be between 1 and 5.',
            ),
        ]

    def __str__(self):
        return f'{self.author} on {self.book}'

    def get_absolute_url(self):
        return f"{reverse('reviews:book-reviews', kwargs={'book_pk': self.book_id})}#review-{self.pk}"

    @property
    def was_edited(self):
        return (self.updated_at - self.created_at).total_seconds() > 60
