import django_filters
from django.contrib.auth import get_user_model

from catalog.models import Book
from library.models import ReadingListEntry
from reviews.models import Review


class BookFilter(django_filters.FilterSet):
    genre = django_filters.NumberFilter(field_name='genres__id')
    author = django_filters.NumberFilter(field_name='authors__id')
    year_from = django_filters.NumberFilter(field_name='publication_year', lookup_expr='gte')
    year_to = django_filters.NumberFilter(field_name='publication_year', lookup_expr='lte')
    min_rating = django_filters.NumberFilter(field_name='average_rating', lookup_expr='gte')

    class Meta:
        model = Book
        fields = ['genre', 'author', 'year_from', 'year_to', 'min_rating']

    @property
    def qs(self):
        return super().qs.distinct()


class ReviewFilter(django_filters.FilterSet):
    book = django_filters.NumberFilter(field_name='book_id')
    author = django_filters.CharFilter(field_name='author__username', lookup_expr='iexact')
    rating = django_filters.NumberFilter(field_name='rating')
    min_rating = django_filters.NumberFilter(field_name='rating', lookup_expr='gte')
    mine = django_filters.BooleanFilter(method='filter_mine')

    class Meta:
        model = Review
        fields = ['book', 'author', 'rating', 'min_rating', 'mine']

    def filter_mine(self, queryset, name, value):
        user = self.request.user
        if value and user.is_authenticated:
            return queryset.filter(author=user)
        if value:
            return queryset.none()
        return queryset


class ReadingListFilter(django_filters.FilterSet):
    status = django_filters.ChoiceFilter(choices=ReadingListEntry.Status.choices)
    book = django_filters.NumberFilter(field_name='book_id')

    class Meta:
        model = ReadingListEntry
        fields = ['status', 'book']
