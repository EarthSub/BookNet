
import catalog.validators
import core.validators
import django.core.validators
import django.db.models.deletion
from decimal import Decimal
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="Genre",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                (
                    "name",
                    models.CharField(
                        error_messages={
                            "unique": "A genre with this name already exists."
                        },
                        max_length=60,
                        unique=True,
                    ),
                ),
                ("description", models.TextField(blank=True)),
            ],
            options={
                "ordering": ["name"],
            },
        ),
        migrations.CreateModel(
            name="Author",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("name", models.CharField(max_length=120)),
                ("biography", models.TextField(blank=True)),
                (
                    "photo",
                    models.ImageField(
                        blank=True,
                        upload_to="authors/",
                        validators=[core.validators.FileSizeValidator(max_mb=2)],
                    ),
                ),
                (
                    "birth_date",
                    models.DateField(
                        blank=True,
                        null=True,
                        validators=[core.validators.validate_not_in_future],
                    ),
                ),
            ],
            options={
                "ordering": ["name"],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("name", "birth_date"),
                        name="unique_author_name_birth_date",
                    )
                ],
            },
        ),
        migrations.CreateModel(
            name="Book",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("title", models.CharField(max_length=200)),
                ("description", models.TextField(blank=True)),
                (
                    "cover",
                    models.ImageField(
                        blank=True,
                        upload_to="covers/",
                        validators=[core.validators.FileSizeValidator(max_mb=3)],
                    ),
                ),
                (
                    "publication_year",
                    models.PositiveSmallIntegerField(
                        blank=True,
                        null=True,
                        validators=[
                            django.core.validators.MinValueValidator(1000),
                            catalog.validators.validate_publication_year,
                        ],
                    ),
                ),
                (
                    "pages",
                    models.PositiveIntegerField(
                        blank=True,
                        null=True,
                        validators=[
                            django.core.validators.MinValueValidator(1),
                            django.core.validators.MaxValueValidator(20000),
                        ],
                    ),
                ),
                (
                    "isbn",
                    models.CharField(
                        blank=True,
                        error_messages={
                            "unique": "A book with this ISBN is already in the catalog."
                        },
                        max_length=17,
                        null=True,
                        unique=True,
                        validators=[catalog.validators.validate_isbn],
                        verbose_name="ISBN",
                    ),
                ),
                (
                    "average_rating",
                    models.DecimalField(
                        decimal_places=2,
                        default=Decimal("0"),
                        editable=False,
                        max_digits=3,
                    ),
                ),
                (
                    "ratings_count",
                    models.PositiveIntegerField(default=0, editable=False),
                ),
                (
                    "authors",
                    models.ManyToManyField(related_name="books", to="catalog.author"),
                ),
                (
                    "created_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="added_books",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    "genres",
                    models.ManyToManyField(related_name="books", to="catalog.genre"),
                ),
            ],
            options={
                "ordering": ["title"],
                "indexes": [
                    models.Index(fields=["title"], name="book_title_idx"),
                    models.Index(fields=["publication_year"], name="book_year_idx"),
                ],
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(
                            ("pages__isnull", True), ("pages__gt", 0), _connector="OR"
                        ),
                        name="book_pages_positive",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("average_rating__gte", 0), ("average_rating__lte", 5)
                        ),
                        name="book_rating_between_0_and_5",
                    ),
                ],
            },
        ),
    ]
