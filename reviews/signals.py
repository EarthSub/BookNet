from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from reviews.models import Review
from reviews.services import refresh_book_rating


@receiver(post_save, sender=Review, dispatch_uid='reviews.refresh_rating_on_save')
def refresh_rating_on_save(sender, instance, raw=False, **kwargs):
    if raw:
        return
    refresh_book_rating(instance.book_id)


@receiver(post_delete, sender=Review, dispatch_uid='reviews.refresh_rating_on_delete')
def refresh_rating_on_delete(sender, instance, **kwargs):
    refresh_book_rating(instance.book_id)
