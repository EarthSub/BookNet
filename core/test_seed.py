import shutil
import tempfile
from io import StringIO
from unittest import mock

from django.contrib.auth import authenticate, get_user_model
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from catalog.models import Author, Book, Genre
from clubs.models import BookPoll, Club, Meeting, Membership, Vote
from core.management.seed_data import catalog
from library.models import ReadingListEntry
from reviews.models import Review

User = get_user_model()
MEDIA = tempfile.mkdtemp()


PASSWORD = 'demo-Pass-1234'


def seed(*args, **options):
    out = StringIO()
    call_command('seed', *args, stdout=out, **options)
    return out.getvalue()


@override_settings(MEDIA_ROOT=MEDIA)
@mock.patch.dict('os.environ', {'SEED_PASSWORD': PASSWORD})
class SeedCommandTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def test_creates_the_demo_data(self):
        output = seed()
        self.assertIn('Demo data is ready.', output)
        self.assertEqual(Book.objects.count(), len(catalog.BOOKS))
        self.assertEqual(Author.objects.count(), len(catalog.AUTHORS))
        self.assertEqual(Genre.objects.count(), len(catalog.GENRES))
        self.assertEqual(Review.objects.count(), len(catalog.REVIEWS))
        self.assertEqual(Club.objects.count(), len(catalog.CLUBS))
        self.assertGreaterEqual(Meeting.objects.count(), 4)
        self.assertGreaterEqual(BookPoll.objects.count(), 3)
        self.assertGreaterEqual(Vote.objects.count(), 6)
        self.assertGreaterEqual(ReadingListEntry.objects.count(), 10)

    def test_running_twice_does_not_duplicate_anything(self):
        seed()
        counts = {model: model.objects.count() for model in (Book, Author, Review, Club, Membership, Meeting, BookPoll, Vote, User)}
        seed()
        self.assertEqual(counts, {model: model.objects.count() for model in counts})

    def test_every_book_has_a_cover_and_a_rating(self):
        seed()
        for book in Book.objects.all():
            self.assertTrue(book.cover, book.title)
        self.assertTrue(Book.objects.filter(ratings_count__gt=0).exists())

    def test_demo_accounts_can_log_in(self):
        seed()
        for username in ('admin', 'moderator', 'librarian', 'anna'):
            self.assertIsNotNone(authenticate(username=username, password=PASSWORD), username)

    def test_custom_password(self):
        seed(password='another-Pass-99')
        self.assertIsNotNone(authenticate(username='anna', password='another-Pass-99'))
        self.assertIsNone(authenticate(username='anna', password=PASSWORD))

    def test_password_comes_from_the_environment(self):
        output = seed()
        self.assertIn(f'anna / {PASSWORD}', output)

    def test_a_random_password_is_generated_when_none_is_configured(self):
        with mock.patch.dict('os.environ', clear=False) as env:
            env.pop('SEED_PASSWORD', None)
            first = seed()
            seed(reset=True)
            second = seed()
        line = next(l for l in first.splitlines() if l.strip().startswith('anna /'))
        generated = line.split(' / ')[1]
        self.assertNotEqual(generated, PASSWORD)
        self.assertGreaterEqual(len(generated), 12)
        self.assertNotIn(line, second)
        self.assertIsNotNone(authenticate(username='anna', password=next(
            l for l in second.splitlines() if l.strip().startswith('anna /')).split(' / ')[1]))

    def test_staff_roles(self):
        seed()
        self.assertTrue(User.objects.get(username='admin').is_superuser)
        moderator = User.objects.get(username='moderator')
        self.assertTrue(moderator.has_perm('reviews.delete_review'))
        self.assertFalse(moderator.is_superuser)
        self.assertFalse(User.objects.get(username='anna').is_staff)

    def test_clubs_have_owners_members_and_pending_requests(self):
        seed()
        club = Club.objects.get(name='Sofia Classics Circle')
        self.assertTrue(Membership.objects.get(club=club, user=club.owner).is_owner)
        self.assertEqual(club.memberships.filter(status=Membership.Status.PENDING).count(), 1)
        self.assertTrue(Club.objects.get(name='Crime and Cocoa').is_private)

    def test_polls_include_an_open_and_a_closed_one(self):
        seed()
        self.assertTrue(BookPoll.objects.filter(is_closed=False).exists())
        self.assertTrue(BookPoll.objects.filter(is_closed=True).exists())

    def test_seeded_pages_render(self):
        seed()
        self.assertContains(self.client.get(reverse('core:home')), 'Foundation')
        book = Book.objects.get(title='Dune')
        self.assertContains(self.client.get(book.get_absolute_url()), 'Frank Herbert')
        self.assertEqual(self.client.get(Club.objects.get(name='Beyond the Stars').get_absolute_url()).status_code, 200)

    def test_reset_removes_only_demo_data(self):
        own = Book.objects.create(title='My Own Book')
        own_user = User.objects.create_user(username='someone', password='x' * 12)
        seed()
        output = seed(reset=True)
        self.assertIn('Demo data removed.', output)
        self.assertEqual(list(Book.objects.all()), [own])
        self.assertEqual(list(User.objects.all()), [own_user])
        self.assertEqual(Club.objects.count(), 0)
        self.assertEqual(Author.objects.count(), 0)

    def test_seed_can_be_run_again_after_reset(self):
        seed()
        seed(reset=True)
        seed()
        self.assertEqual(Book.objects.count(), len(catalog.BOOKS))


class SeedDataTests(TestCase):
    def test_isbns_are_valid_and_unique(self):
        from catalog.validators import validate_isbn
        isbns = [book['isbn'] for book in catalog.BOOKS]
        self.assertEqual(len(isbns), len(set(isbns)))
        for isbn in isbns:
            validate_isbn(isbn)

    def test_data_references_are_consistent(self):
        slugs = {book['slug'] for book in catalog.BOOKS}
        usernames = {item['username'] for item in catalog.USERS + catalog.STAFF}
        for book in catalog.BOOKS:
            self.assertTrue(set(book['authors']) <= set(catalog.AUTHORS), book['title'])
            self.assertTrue(set(book['genres']) <= set(catalog.GENRES), book['title'])
        for username, slug, rating, title, text in catalog.REVIEWS:
            self.assertIn(username, usernames)
            self.assertIn(slug, slugs)
            self.assertTrue(1 <= rating <= 5)
            self.assertGreaterEqual(len(text), Review.MIN_TEXT_LENGTH)
        pairs = [(item[0], item[1]) for item in catalog.REVIEWS]
        self.assertEqual(len(pairs), len(set(pairs)))
        for club in catalog.CLUBS:
            self.assertTrue(set(club['books']) <= slugs)
            for poll in club['polls']:
                self.assertTrue(set(poll['options']) <= set(club['books']), poll['question'])
                for username, index in poll['votes'].items():
                    self.assertLess(index, len(poll['options']))
