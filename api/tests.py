from datetime import timedelta
from decimal import Decimal
from unittest import mock

from django.contrib.auth.models import Group
from django.core.cache import cache
from django.urls import reverse
from django.utils import timezone
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase
from rest_framework.throttling import SimpleRateThrottle

from accounts.groups import MODERATORS
from accounts.models import AppUser
from catalog.models import Author, Book, Genre
from clubs.models import Club, Membership
from library.models import ReadingListEntry
from reviews.models import Review

PASSWORD = 'Str0ng-Passw0rd!'
LONG_TEXT = 'A wonderful story that I enjoyed a lot.'
Status = ReadingListEntry.Status


def make_user(username='reader', moderator=False):
    user = AppUser.objects.create_user(username=username, email=f'{username}@example.com', password=PASSWORD)
    if moderator:
        user.groups.add(Group.objects.get(name=MODERATORS))
    return user


def make_book(title='The Hobbit', author='J. R. R. Tolkien', genre='Fantasy', **extra):
    book = Book.objects.create(title=title, **extra)
    book.authors.add(Author.objects.get_or_create(name=author)[0])
    book.genres.add(Genre.objects.get_or_create(name=genre)[0])
    return book


def make_review(book, author, rating=5, text=LONG_TEXT):
    return Review.objects.create(book=book, author=author, rating=rating, text=text)


def make_club(owner, name='Night Owls', **extra):
    return Club.objects.create(name=name, owner=owner, **extra)


class ApiTestCase(APITestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)


class ApiRootAndDocsTests(ApiTestCase):
    def test_api_root_lists_the_endpoints(self):
        response = self.client.get(reverse('api:api-root'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(set(response.data), {'books', 'reviews', 'clubs', 'my-reading-list'})

    def test_schema_and_docs_are_available(self):
        self.assertEqual(self.client.get(reverse('api:schema')).status_code, 200)
        response = self.client.get(reverse('api:docs'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'swagger')

    def test_schema_describes_every_endpoint(self):
        response = self.client.get(reverse('api:schema'), {'format': 'json'})
        paths = response.json()['paths']
        for path in ('/api/books/', '/api/reviews/', '/api/clubs/', '/api/my-reading-list/', '/api/auth/token/'):
            self.assertIn(path, paths)


class BookApiTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.hobbit = make_book('The Hobbit', 'J. R. R. Tolkien', 'Fantasy', publication_year=1937, isbn='9780547928227')
        self.dune = make_book('Dune', 'Frank Herbert', 'Science Fiction', publication_year=1965)
        self.emma = make_book('Emma', 'Jane Austen', 'Classics', publication_year=1815)
        self.list_url = reverse('api:book-list')

    def titles(self, response):
        return [item['title'] for item in response.data['results']]

    def test_list_is_public_and_paginated(self):
        response = self.client.get(self.list_url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['count'], 3)
        self.assertEqual(self.titles(response), ['Dune', 'Emma', 'The Hobbit'])

    def test_list_item_shape(self):
        item = self.client.get(self.list_url).data['results'][2]
        self.assertEqual(
            set(item),
            {'id', 'url', 'title', 'authors', 'genres', 'publication_year', 'cover', 'average_rating', 'ratings_count'},
        )
        self.assertEqual(item['authors'][0]['name'], 'J. R. R. Tolkien')
        self.assertTrue(item['url'].endswith(f'/api/books/{self.hobbit.pk}/'))

    def test_page_size_is_capped(self):
        for index in range(60):
            make_book(f'Extra {index}', 'Many Writers', 'Fantasy')
        response = self.client.get(self.list_url, {'page_size': 500})
        self.assertEqual(len(response.data['results']), 50)
        self.assertIsNotNone(response.data['next'])

    def test_second_page(self):
        for index in range(15):
            make_book(f'Extra {index}', 'Many Writers', 'Fantasy')
        response = self.client.get(self.list_url, {'page': 2})
        self.assertEqual(len(response.data['results']), 6)
        self.assertIsNone(response.data['next'])

    def test_detail_has_extra_fields(self):
        response = self.client.get(reverse('api:book-detail', kwargs={'pk': self.hobbit.pk}))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['isbn'], '9780547928227')
        self.assertTrue(response.data['reviews_url'].endswith(f'/api/books/{self.hobbit.pk}/reviews/'))
        self.assertIn('description', response.data)

    def test_unknown_book_is_404(self):
        self.assertEqual(self.client.get(reverse('api:book-detail', kwargs={'pk': 999})).status_code, 404)

    def test_books_cannot_be_written_through_the_api(self):
        self.client.force_authenticate(make_user())
        self.assertEqual(self.client.post(self.list_url, {'title': 'New'}).status_code, 405)
        url = reverse('api:book-detail', kwargs={'pk': self.hobbit.pk})
        self.assertEqual(self.client.delete(url).status_code, 405)
        self.assertEqual(self.client.patch(url, {'title': 'X'}).status_code, 405)

    def test_search_by_title_author_and_isbn(self):
        self.assertEqual(self.titles(self.client.get(self.list_url, {'search': 'dune'})), ['Dune'])
        self.assertEqual(self.titles(self.client.get(self.list_url, {'search': 'austen'})), ['Emma'])
        self.assertEqual(self.titles(self.client.get(self.list_url, {'search': '9780547928227'})), ['The Hobbit'])

    def test_filter_by_genre_and_author(self):
        genre = Genre.objects.get(name='Fantasy')
        author = Author.objects.get(name='Jane Austen')
        self.assertEqual(self.titles(self.client.get(self.list_url, {'genre': genre.pk})), ['The Hobbit'])
        self.assertEqual(self.titles(self.client.get(self.list_url, {'author': author.pk})), ['Emma'])

    def test_filter_by_year_range(self):
        response = self.client.get(self.list_url, {'year_from': 1900, 'year_to': 1950})
        self.assertEqual(self.titles(response), ['The Hobbit'])

    def test_filter_by_minimum_rating(self):
        make_review(self.dune, make_user('fan'), rating=5)
        self.assertEqual(self.titles(self.client.get(self.list_url, {'min_rating': 4})), ['Dune'])

    def test_filter_does_not_duplicate_books_with_many_genres(self):
        self.hobbit.genres.add(Genre.objects.get(name='Classics'))
        response = self.client.get(self.list_url, {'genre': Genre.objects.get(name='Classics').pk})
        self.assertEqual(sorted(self.titles(response)), ['Emma', 'The Hobbit'])

    def test_ordering(self):
        response = self.client.get(self.list_url, {'ordering': '-publication_year'})
        self.assertEqual(self.titles(response), ['Dune', 'The Hobbit', 'Emma'])

    def test_invalid_filter_value_is_a_400(self):
        self.assertEqual(self.client.get(self.list_url, {'genre': 'abc'}).status_code, 400)

    def test_list_uses_a_constant_number_of_queries(self):
        for index in range(8):
            make_book(f'Extra {index}', f'Author {index}', f'Genre {index}')
        self.client.get(self.list_url)
        with self.assertNumQueries(4):
            self.client.get(self.list_url)

    def test_reviews_of_a_book(self):
        make_review(self.hobbit, make_user('first'), rating=4)
        make_review(self.hobbit, make_user('second'), rating=2)
        make_review(self.dune, make_user('third'), rating=5)
        url = reverse('api:book-reviews', kwargs={'pk': self.hobbit.pk})
        response = self.client.get(url)
        self.assertEqual(response.data['count'], 2)
        self.assertEqual({item['book'] for item in response.data['results']}, {self.hobbit.pk})

    def test_reviews_of_unknown_book_is_404(self):
        self.assertEqual(self.client.get(reverse('api:book-reviews', kwargs={'pk': 999})).status_code, 404)


class ReviewApiReadTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.book = make_book()
        self.other_book = make_book('Dune', 'Frank Herbert', 'Science Fiction')
        self.ann = make_user('ann')
        self.bob = make_user('bob')
        self.first = make_review(self.book, self.ann, rating=5)
        self.second = make_review(self.other_book, self.bob, rating=2, text='Too slow for my taste really.')
        self.list_url = reverse('api:review-list')

    def test_list_and_detail_are_public(self):
        response = self.client.get(self.list_url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['count'], 2)
        detail = self.client.get(reverse('api:review-detail', kwargs={'pk': self.first.pk}))
        self.assertEqual(detail.data['author'], 'ann')
        self.assertEqual(detail.data['book_title'], 'The Hobbit')
        self.assertFalse(detail.data['was_edited'])

    def test_newest_review_comes_first(self):
        self.assertEqual(self.client.get(self.list_url).data['results'][0]['id'], self.second.pk)

    def test_filters(self):
        self.assertEqual(self.client.get(self.list_url, {'book': self.book.pk}).data['count'], 1)
        self.assertEqual(self.client.get(self.list_url, {'author': 'BOB'}).data['count'], 1)
        self.assertEqual(self.client.get(self.list_url, {'rating': 2}).data['count'], 1)
        self.assertEqual(self.client.get(self.list_url, {'min_rating': 3}).data['count'], 1)

    def test_search(self):
        self.assertEqual(self.client.get(self.list_url, {'search': 'slow'}).data['count'], 1)
        self.assertEqual(self.client.get(self.list_url, {'search': 'dune'}).data['count'], 1)

    def test_mine_filter(self):
        self.client.force_authenticate(self.ann)
        response = self.client.get(self.list_url, {'mine': 'true'})
        self.assertEqual([item['author'] for item in response.data['results']], ['ann'])

    def test_mine_filter_is_empty_for_anonymous_users(self):
        self.assertEqual(self.client.get(self.list_url, {'mine': 'true'}).data['count'], 0)

    def test_list_uses_a_constant_number_of_queries(self):
        for index in range(8):
            make_review(self.book, make_user(f'fan{index}'))
        self.client.get(self.list_url)
        with self.assertNumQueries(2):
            self.client.get(self.list_url)


class ReviewApiWriteTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.book = make_book()
        self.ann = make_user('ann')
        self.bob = make_user('bob')
        self.moderator = make_user('mod', moderator=True)
        self.list_url = reverse('api:review-list')
        self.payload = {'book': self.book.pk, 'rating': 4, 'title': ' Cosy   read ', 'text': LONG_TEXT}

    def detail(self, review):
        return reverse('api:review-detail', kwargs={'pk': review.pk})

    def test_anonymous_cannot_write(self):
        response = self.client.post(self.list_url, self.payload)
        self.assertIn(response.status_code, (401, 403))
        self.assertEqual(Review.objects.count(), 0)

    def test_member_creates_a_review_and_the_rating_updates(self):
        self.client.force_authenticate(self.ann)
        response = self.client.post(self.list_url, self.payload)
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data['author'], 'ann')
        self.assertEqual(response.data['title'], 'Cosy read')
        self.book.refresh_from_db()
        self.assertEqual((self.book.ratings_count, self.book.average_rating), (1, Decimal('4.00')))

    def test_author_in_payload_is_ignored(self):
        self.client.force_authenticate(self.ann)
        response = self.client.post(self.list_url, {**self.payload, 'author': 'bob'})
        self.assertEqual(Review.objects.get(pk=response.data['id']).author, self.ann)

    def test_user_without_permission_cannot_create(self):
        self.ann.groups.clear()
        self.client.force_authenticate(self.ann)
        self.assertEqual(self.client.post(self.list_url, self.payload).status_code, 403)

    def test_duplicate_review_is_rejected(self):
        make_review(self.book, self.ann)
        self.client.force_authenticate(self.ann)
        response = self.client.post(self.list_url, self.payload)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data['book'], ['You have already reviewed this book.'])

    def test_invalid_rating_values(self):
        self.client.force_authenticate(self.ann)
        for rating in (0, 6, 'x'):
            response = self.client.post(self.list_url, {**self.payload, 'rating': rating})
            self.assertEqual(response.status_code, 400)
            self.assertIn('rating', response.data)

    def test_missing_fields_have_friendly_messages(self):
        self.client.force_authenticate(self.ann)
        response = self.client.post(self.list_url, {'book': self.book.pk})
        self.assertEqual(response.data['rating'], ['Please choose a rating from 1 to 5.'])
        self.assertEqual(response.data['text'], ['Please write a few words about the book.'])

    def test_short_text_is_rejected(self):
        self.client.force_authenticate(self.ann)
        response = self.client.post(self.list_url, {**self.payload, 'text': '  tiny '})
        self.assertEqual(response.status_code, 400)
        self.assertIn('too short', response.data['text'][0])
        response = self.client.post(self.list_url, {**self.payload, 'text': '   '})
        self.assertEqual(response.status_code, 400)

    def test_unknown_book_is_rejected(self):
        self.client.force_authenticate(self.ann)
        self.assertEqual(self.client.post(self.list_url, {**self.payload, 'book': 999}).status_code, 400)

    def test_owner_can_patch_and_put(self):
        review = make_review(self.book, self.ann, rating=2)
        self.client.force_authenticate(self.ann)
        response = self.client.patch(self.detail(review), {'rating': 5})
        self.assertEqual(response.status_code, 200)
        self.book.refresh_from_db()
        self.assertEqual(self.book.average_rating, Decimal('5.00'))
        response = self.client.put(self.detail(review), {**self.payload, 'rating': 3})
        self.assertEqual(response.status_code, 200, response.data)
        review.refresh_from_db()
        self.assertEqual(review.rating, 3)

    def test_book_of_a_review_cannot_change(self):
        review = make_review(self.book, self.ann)
        other = make_book('Dune', 'Frank Herbert', 'Science Fiction')
        self.client.force_authenticate(self.ann)
        response = self.client.patch(self.detail(review), {'book': other.pk})
        self.assertEqual(response.status_code, 400)
        self.assertIn('book', response.data)

    def test_other_users_cannot_edit_or_delete(self):
        review = make_review(self.book, self.ann)
        self.client.force_authenticate(self.bob)
        self.assertEqual(self.client.patch(self.detail(review), {'rating': 1}).status_code, 403)
        self.assertEqual(self.client.delete(self.detail(review)).status_code, 403)
        review.refresh_from_db()
        self.assertEqual(review.rating, 5)

    def test_moderator_can_edit_and_delete_any_review(self):
        review = make_review(self.book, self.ann)
        self.client.force_authenticate(self.moderator)
        self.assertEqual(self.client.patch(self.detail(review), {'title': 'Moderated'}).status_code, 200)
        self.assertEqual(self.client.delete(self.detail(review)).status_code, 204)

    def test_owner_delete_recalculates_the_rating(self):
        keep = make_review(self.book, self.bob, rating=4)
        gone = make_review(self.book, self.ann, rating=2)
        self.client.force_authenticate(self.ann)
        self.assertEqual(self.client.delete(self.detail(gone)).status_code, 204)
        self.book.refresh_from_db()
        self.assertEqual((self.book.ratings_count, self.book.average_rating), (1, Decimal('4.00')))
        self.assertTrue(Review.objects.filter(pk=keep.pk).exists())

    def test_token_authentication_works(self):
        token = Token.objects.create(user=self.ann)
        response = self.client.post(
            self.list_url, self.payload, HTTP_AUTHORIZATION=f'Token {token.key}'
        )
        self.assertEqual(response.status_code, 201, response.data)

    def test_wrong_token_is_rejected(self):
        response = self.client.post(self.list_url, self.payload, HTTP_AUTHORIZATION='Token wrong')
        self.assertEqual(response.status_code, 401)
        self.assertIn('Token', response['WWW-Authenticate'])

    def test_write_throttle(self):
        self.client.force_authenticate(self.ann)
        books = [make_book(f'Book {index}', 'Many Writers', 'Fantasy') for index in range(3)]
        with mock.patch.dict(SimpleRateThrottle.THROTTLE_RATES, {'review_write': '2/hour'}):
            statuses = [
                self.client.post(self.list_url, {**self.payload, 'book': book.pk}).status_code for book in books
            ]
        self.assertEqual(statuses, [201, 201, 429])

    def test_reading_is_not_affected_by_the_write_throttle(self):
        with mock.patch.dict(SimpleRateThrottle.THROTTLE_RATES, {'review_write': '1/hour'}):
            for _ in range(3):
                self.assertEqual(self.client.get(self.list_url).status_code, 200)


class ClubApiTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.owner = make_user('owner')
        self.member = make_user('member')
        self.stranger = make_user('stranger')
        self.public = make_club(self.owner, 'Open Pages')
        self.private = make_club(self.owner, 'Secret Shelf', is_private=True)
        Membership.objects.create(club=self.public, user=self.member)
        Membership.objects.create(club=self.private, user=self.member)
        self.list_url = reverse('api:club-list')

    def names(self, user):
        self.client.force_authenticate(user)
        return [item['name'] for item in self.client.get(self.list_url).data['results']]

    def test_anonymous_users_are_rejected(self):
        self.assertIn(self.client.get(self.list_url).status_code, (401, 403))

    def test_stranger_sees_only_public_clubs(self):
        self.assertEqual(self.names(self.stranger), ['Open Pages'])

    def test_members_and_owner_see_private_clubs(self):
        self.assertEqual(self.names(self.member), ['Open Pages', 'Secret Shelf'])
        self.assertEqual(self.names(self.owner), ['Open Pages', 'Secret Shelf'])

    def test_pending_member_does_not_see_the_private_club(self):
        pending = make_user('pending')
        Membership.objects.create(club=self.private, user=pending, status=Membership.Status.PENDING)
        self.assertEqual(self.names(pending), ['Open Pages'])

    def test_private_club_detail_is_hidden_from_strangers(self):
        self.client.force_authenticate(self.stranger)
        url = reverse('api:club-detail', kwargs={'pk': self.private.pk})
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_member_count_and_membership_flag(self):
        self.client.force_authenticate(self.member)
        data = {item['name']: item for item in self.client.get(self.list_url).data['results']}
        self.assertEqual(data['Open Pages']['member_count'], 2)
        self.assertTrue(data['Open Pages']['is_member'])
        self.client.force_authenticate(self.stranger)
        data = self.client.get(self.list_url).data['results'][0]
        self.assertFalse(data['is_member'])

    def test_club_shows_shelf_books(self):
        book = make_book()
        self.public.books.add(book)
        self.client.force_authenticate(self.stranger)
        response = self.client.get(reverse('api:club-detail', kwargs={'pk': self.public.pk}))
        self.assertEqual(response.data['books'], [{'id': book.pk, 'title': 'The Hobbit'}])
        self.assertEqual(response.data['owner'], 'owner')

    def test_clubs_are_read_only(self):
        self.client.force_authenticate(self.owner)
        self.assertEqual(self.client.post(self.list_url, {'name': 'New'}).status_code, 405)
        url = reverse('api:club-detail', kwargs={'pk': self.public.pk})
        self.assertEqual(self.client.delete(url).status_code, 405)

    def test_search(self):
        self.client.force_authenticate(self.member)
        response = self.client.get(self.list_url, {'search': 'secret'})
        self.assertEqual([item['name'] for item in response.data['results']], ['Secret Shelf'])

    def test_list_uses_a_constant_number_of_queries(self):
        for index in range(6):
            club = make_club(self.owner, f'Club {index}')
            club.books.add(make_book(f'Book {index}', f'Writer {index}', f'Genre {index}'))
        self.client.force_authenticate(self.member)
        self.client.get(self.list_url)
        with self.assertNumQueries(4):
            self.client.get(self.list_url)


class ReadingListApiTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.ann = make_user('ann')
        self.bob = make_user('bob')
        self.book = make_book()
        self.other_book = make_book('Dune', 'Frank Herbert', 'Science Fiction')
        self.list_url = reverse('api:reading-list-list')

    def detail(self, entry):
        return reverse('api:reading-list-detail', kwargs={'pk': entry.pk})

    def test_anonymous_users_are_rejected(self):
        self.assertIn(self.client.get(self.list_url).status_code, (401, 403))

    def test_only_own_entries_are_listed(self):
        ReadingListEntry.objects.create(user=self.ann, book=self.book)
        ReadingListEntry.objects.create(user=self.bob, book=self.other_book)
        self.client.force_authenticate(self.ann)
        response = self.client.get(self.list_url)
        self.assertEqual([item['book_title'] for item in response.data['results']], ['The Hobbit'])

    def test_add_a_book(self):
        self.client.force_authenticate(self.ann)
        response = self.client.post(self.list_url, {'book': self.book.pk, 'status': 'reading', 'note': ' halfway  '})
        self.assertEqual(response.status_code, 201, response.data)
        entry = ReadingListEntry.objects.get()
        self.assertEqual((entry.user, entry.status, entry.note), (self.ann, 'reading', 'halfway'))
        self.assertEqual(response.data['status_display'], 'Currently reading')

    def test_default_status_is_want_to_read(self):
        self.client.force_authenticate(self.ann)
        response = self.client.post(self.list_url, {'book': self.book.pk})
        self.assertEqual(response.data['status'], 'want')

    def test_duplicate_book_is_rejected(self):
        ReadingListEntry.objects.create(user=self.ann, book=self.book)
        self.client.force_authenticate(self.ann)
        response = self.client.post(self.list_url, {'book': self.book.pk})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data['book'], ['This book is already in your library.'])

    def test_read_without_date_defaults_to_today(self):
        self.client.force_authenticate(self.ann)
        response = self.client.post(self.list_url, {'book': self.book.pk, 'status': 'read'})
        self.assertEqual(response.data['finished_on'], timezone.localdate().isoformat())

    def test_finish_date_rules(self):
        self.client.force_authenticate(self.ann)
        response = self.client.post(self.list_url, {'book': self.book.pk, 'status': 'reading', 'finished_on': '2026-01-01'})
        self.assertEqual(response.status_code, 400)
        self.assertIn('finished_on', response.data)
        tomorrow = (timezone.localdate() + timedelta(days=1)).isoformat()
        response = self.client.post(self.list_url, {'book': self.book.pk, 'status': 'read', 'finished_on': tomorrow})
        self.assertEqual(response.data['finished_on'], ['The finish date cannot be in the future.'])

    def test_invalid_status_is_rejected(self):
        self.client.force_authenticate(self.ann)
        self.assertEqual(self.client.post(self.list_url, {'book': self.book.pk, 'status': 'finished'}).status_code, 400)

    def test_changing_status_updates_the_finish_date(self):
        entry = ReadingListEntry.objects.create(user=self.ann, book=self.book, status=Status.READING)
        self.client.force_authenticate(self.ann)
        response = self.client.patch(self.detail(entry), {'status': 'read'})
        self.assertEqual(response.data['finished_on'], timezone.localdate().isoformat())
        response = self.client.patch(self.detail(entry), {'status': 'reading'})
        self.assertIsNone(response.data['finished_on'])

    def test_book_of_an_entry_cannot_change(self):
        entry = ReadingListEntry.objects.create(user=self.ann, book=self.book)
        self.client.force_authenticate(self.ann)
        response = self.client.patch(self.detail(entry), {'book': self.other_book.pk})
        self.assertEqual(response.status_code, 400)

    def test_other_users_entries_are_not_reachable(self):
        entry = ReadingListEntry.objects.create(user=self.bob, book=self.book)
        self.client.force_authenticate(self.ann)
        self.assertEqual(self.client.get(self.detail(entry)).status_code, 404)
        self.assertEqual(self.client.patch(self.detail(entry), {'status': 'read'}).status_code, 404)
        self.assertEqual(self.client.delete(self.detail(entry)).status_code, 404)
        self.assertTrue(ReadingListEntry.objects.filter(pk=entry.pk).exists())

    def test_delete_own_entry(self):
        entry = ReadingListEntry.objects.create(user=self.ann, book=self.book)
        self.client.force_authenticate(self.ann)
        self.assertEqual(self.client.delete(self.detail(entry)).status_code, 204)
        self.assertEqual(ReadingListEntry.objects.count(), 0)

    def test_filter_by_status_and_search(self):
        ReadingListEntry.objects.create(user=self.ann, book=self.book, status=Status.READING)
        ReadingListEntry.objects.create(user=self.ann, book=self.other_book, status=Status.WANT_TO_READ, note='from Sam')
        self.client.force_authenticate(self.ann)
        self.assertEqual(self.client.get(self.list_url, {'status': 'reading'}).data['count'], 1)
        self.assertEqual(self.client.get(self.list_url, {'search': 'sam'}).data['count'], 1)
        self.assertEqual(self.client.get(self.list_url, {'status': 'nope'}).status_code, 400)

    def test_user_without_permission_cannot_add(self):
        self.ann.groups.clear()
        self.client.force_authenticate(self.ann)
        self.assertEqual(self.client.post(self.list_url, {'book': self.book.pk}).status_code, 403)

    def test_list_uses_a_constant_number_of_queries(self):
        for index in range(6):
            ReadingListEntry.objects.create(user=self.ann, book=make_book(f'Book {index}', f'Writer {index}', 'Fantasy'))
        self.client.force_authenticate(self.ann)
        self.client.get(self.list_url)
        with self.assertNumQueries(2):
            self.client.get(self.list_url)


class TokenApiTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.user = make_user('ann')
        self.url = reverse('api:token')

    def test_token_is_issued_for_valid_credentials(self):
        response = self.client.post(self.url, {'username': 'ann', 'password': PASSWORD})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['token'], Token.objects.get(user=self.user).key)

    def test_same_token_is_returned_every_time(self):
        first = self.client.post(self.url, {'username': 'ann', 'password': PASSWORD}).data['token']
        second = self.client.post(self.url, {'username': 'ann', 'password': PASSWORD}).data['token']
        self.assertEqual(first, second)

    def test_wrong_password_is_rejected(self):
        response = self.client.post(self.url, {'username': 'ann', 'password': 'nope'})
        self.assertEqual(response.status_code, 400)
        self.assertNotIn('token', response.data)

    def test_issued_token_authenticates_requests(self):
        token = self.client.post(self.url, {'username': 'ann', 'password': PASSWORD}).data['token']
        response = self.client.get(reverse('api:reading-list-list'), HTTP_AUTHORIZATION=f'Token {token}')
        self.assertEqual(response.status_code, 200)

    def test_login_attempts_are_throttled(self):
        with mock.patch.dict(SimpleRateThrottle.THROTTLE_RATES, {'auth': '3/min'}):
            statuses = [
                self.client.post(self.url, {'username': 'ann', 'password': 'bad'}).status_code for _ in range(4)
            ]
        self.assertEqual(statuses, [400, 400, 400, 429])


class AnonymousThrottleTests(ApiTestCase):
    def test_anonymous_requests_are_rate_limited(self):
        url = reverse('api:book-list')
        with mock.patch.dict(SimpleRateThrottle.THROTTLE_RATES, {'anon': '3/min'}):
            statuses = [self.client.get(url).status_code for _ in range(4)]
        self.assertEqual(statuses, [200, 200, 200, 429])
