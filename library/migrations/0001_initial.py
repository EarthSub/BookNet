import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        ("catalog", "0001_initial"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="ReadingListEntry",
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
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("want", "Want to read"),
                            ("reading", "Currently reading"),
                            ("read", "Read"),
                        ],
                        default="want",
                        max_length=10,
                    ),
                ),
                ("finished_on", models.DateField(blank=True, null=True)),
                ("note", models.CharField(blank=True, max_length=200)),
                (
                    "book",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="reading_entries",
                        to="catalog.book",
                    ),
                ),
                (
                    "user",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="reading_list",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "verbose_name": "reading list entry",
                "verbose_name_plural": "reading list entries",
                "ordering": ["-updated_at", "-pk"],
                "indexes": [
                    models.Index(
                        fields=["user", "status"], name="library_user_status_idx"
                    )
                ],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("user", "book"),
                        name="library_one_entry_per_user_and_book",
                        violation_error_message="This book is already in your library.",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("status", "read"),
                            ("finished_on__isnull", True),
                            _connector="OR",
                        ),
                        name="library_finish_date_only_when_read",
                        violation_error_message="Only books marked as read can have a finish date.",
                    ),
                ],
            },
        ),
    ]
