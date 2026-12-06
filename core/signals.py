from django.db.models.signals import m2m_changed, post_delete, post_save
from django.dispatch import receiver

from catalog.models import Author, Book
from clubs.models import Club
from core.cache import invalidate_home_cache


@receiver([post_save, post_delete], sender=Book, dispatch_uid='core.invalidate_on_book')
@receiver([post_save, post_delete], sender=Author, dispatch_uid='core.invalidate_on_author')
@receiver([post_save, post_delete], sender=Club, dispatch_uid='core.invalidate_on_club')
def invalidate_on_change(sender, **kwargs):
    invalidate_home_cache()


@receiver(m2m_changed, sender=Book.authors.through, dispatch_uid='core.invalidate_on_book_authors')
@receiver(m2m_changed, sender=Book.genres.through, dispatch_uid='core.invalidate_on_book_genres')
def invalidate_on_book_relations(sender, **kwargs):
    invalidate_home_cache()
