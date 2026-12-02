from decimal import Decimal

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q
from django.urls import reverse

from catalog.validators import normalize_isbn, validate_isbn, validate_publication_year
from core.models import TimeStampedModel
from core.validators import FileSizeValidator, validate_not_in_future


class Genre(models.Model):

    name = models.CharField(
        max_length=60,
        unique=True,
        error_messages={'unique': 'A genre with this name already exists.'},
    )
    description = models.TextField(blank=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return f"{reverse('catalog:book-list')}?genre={self.pk}"


class Author(TimeStampedModel):

    name = models.CharField(max_length=120)
    biography = models.TextField(blank=True)
    photo = models.ImageField(
        upload_to='authors/',
        blank=True,
        validators=[FileSizeValidator(max_mb=2)],
    )
    birth_date = models.DateField(null=True, blank=True, validators=[validate_not_in_future])

    class Meta:
        ordering = ['name']
        constraints = [
            models.UniqueConstraint(fields=['name', 'birth_date'], name='unique_author_name_birth_date'),
        ]

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse('catalog:author-detail', kwargs={'pk': self.pk})


class BookQuerySet(models.QuerySet):

    def with_related(self):
        return self.prefetch_related('authors', 'genres')

    def search(self, term):
        term = (term or '').strip()
        if not term:
            return self
        return self.filter(
            Q(title__icontains=term)
            | Q(authors__name__icontains=term)
            | Q(isbn__icontains=normalize_isbn(term))
        ).distinct()

    def rated_at_least(self, value):
        return self.filter(average_rating__gte=value)

    def published_between(self, year_from=None, year_to=None):
        queryset = self
        if year_from is not None:
            queryset = queryset.filter(publication_year__gte=year_from)
        if year_to is not None:
            queryset = queryset.filter(publication_year__lte=year_to)
        return queryset


class Book(TimeStampedModel):

    title = models.CharField(max_length=200)
    authors = models.ManyToManyField(Author, related_name='books')
    genres = models.ManyToManyField(Genre, related_name='books')
    description = models.TextField(blank=True)
    cover = models.ImageField(
        upload_to='covers/',
        blank=True,
        validators=[FileSizeValidator(max_mb=3)],
    )
    publication_year = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        validators=[MinValueValidator(1000), validate_publication_year],
    )
    pages = models.PositiveIntegerField(
        null=True,
        blank=True,
        validators=[MinValueValidator(1), MaxValueValidator(20000)],
    )
    isbn = models.CharField(
        'ISBN',
        max_length=17,
        unique=True,
        null=True,
        blank=True,
        validators=[validate_isbn],
        error_messages={'unique': 'A book with this ISBN is already in the catalog.'},
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='added_books',
    )
    average_rating = models.DecimalField(
        max_digits=3,
        decimal_places=2,
        default=Decimal('0'),
        editable=False,
    )
    ratings_count = models.PositiveIntegerField(default=0, editable=False)

    objects = BookQuerySet.as_manager()

    class Meta:
        ordering = ['title']
        indexes = [
            models.Index(fields=['title'], name='book_title_idx'),
            models.Index(fields=['publication_year'], name='book_year_idx'),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(pages__isnull=True) | Q(pages__gt=0),
                name='book_pages_positive',
            ),
            models.CheckConstraint(
                condition=Q(average_rating__gte=0) & Q(average_rating__lte=5),
                name='book_rating_between_0_and_5',
            ),
        ]

    def __str__(self):
        return self.title

    def save(self, *args, **kwargs):
        self.isbn = normalize_isbn(self.isbn) or None
        super().save(*args, **kwargs)

    def get_absolute_url(self):
        return reverse('catalog:book-detail', kwargs={'pk': self.pk})

    @property
    def author_names(self):
        return ', '.join(author.name for author in self.authors.all())

    @property
    def has_ratings(self):
        return self.ratings_count > 0
