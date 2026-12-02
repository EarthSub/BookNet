from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.template import Context, Template
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.groups import LIBRARIANS
from accounts.models import AppUser
from catalog.forms import AuthorForm, BookFilterForm, BookForm, GenreForm
from catalog.models import Author, Book, Genre
from catalog.templatetags.catalog_tags import reading_time, star_rating
from catalog.validators import normalize_isbn, validate_isbn, validate_publication_year

PASSWORD = 'Str0ng-Passw0rd!'
VALID_ISBN13 = '9780261102217'
VALID_ISBN10 = '0261102214'


def make_user(username='reader', group=None):
    user = AppUser.objects.create_user(username=username, email=f'{username}@example.com', password=PASSWORD)
    if group:
        user.groups.add(Group.objects.get(name=group))
    return user


def make_book(title='The Hobbit', created_by=None, authors=None, genres=None, **extra):
    book = Book.objects.create(title=title, created_by=created_by, **extra)
    book.authors.set(authors or [Author.objects.get_or_create(name='J. R. R. Tolkien')[0]])
    book.genres.set(genres or [Genre.objects.get_or_create(name='Fantasy')[0]])
    return book


class ValidatorTests(TestCase):
    def test_valid_isbn_13_and_10(self):
        validate_isbn(VALID_ISBN13)
        validate_isbn(VALID_ISBN10)
        validate_isbn('978-0-261-10221-7')

    def test_invalid_isbn_checksum_is_rejected(self):
        with self.assertRaises(ValidationError):
            validate_isbn('9780261102218')

    def test_invalid_isbn_length_is_rejected(self):
        with self.assertRaises(ValidationError):
            validate_isbn('12345')

    def test_normalize_isbn_strips_separators(self):
        self.assertEqual(normalize_isbn(' 978-0-261-10221-7 '), VALID_ISBN13)

    def test_future_publication_year_is_rejected(self):
        with self.assertRaises(ValidationError):
            validate_publication_year(timezone.localdate().year + 1)
        validate_publication_year(timezone.localdate().year)


class ModelTests(TestCase):
    def test_book_str_and_absolute_url(self):
        book = make_book()
        self.assertEqual(str(book), 'The Hobbit')
        self.assertEqual(book.get_absolute_url(), reverse('catalog:book-detail', args=[book.pk]))

    def test_isbn_is_normalised_and_blank_becomes_none(self):
        book = make_book(isbn='978-0-261-10221-7')
        self.assertEqual(book.isbn, VALID_ISBN13)
        other = make_book('Another', isbn='')
        self.assertIsNone(other.isbn)

    def test_isbn_must_be_unique(self):
        make_book(isbn=VALID_ISBN13)
        duplicate = Book(title='Copy', isbn=VALID_ISBN13)
        with self.assertRaises(ValidationError):
            duplicate.full_clean()

    def test_zero_pages_violates_check_constraint(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Book.objects.create(title='Empty', pages=0)

    def test_rating_outside_range_violates_check_constraint(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Book.objects.create(title='Too good', average_rating=5.5)

    def test_author_name_and_birth_date_must_be_unique(self):
        Author.objects.create(name='Same', birth_date='1950-01-01')
        with self.assertRaises(IntegrityError), transaction.atomic():
            Author.objects.create(name='Same', birth_date='1950-01-01')

    def test_author_names_property(self):
        first = Author.objects.create(name='Terry Pratchett')
        second = Author.objects.create(name='Neil Gaiman')
        book = make_book('Good Omens', authors=[first, second])
        self.assertEqual(book.author_names, 'Neil Gaiman, Terry Pratchett')

    def test_queryset_search_matches_title_author_and_isbn(self):
        make_book('Dune', isbn=VALID_ISBN13, authors=[Author.objects.create(name='Frank Herbert')])
        make_book('Emma', authors=[Author.objects.create(name='Jane Austen')])
        self.assertEqual(Book.objects.search('dune').count(), 1)
        self.assertEqual(Book.objects.search('austen').count(), 1)
        self.assertEqual(Book.objects.search('978-0-261-10221-7').count(), 1)
        self.assertEqual(Book.objects.search('').count(), 2)

    def test_deleting_creator_keeps_the_book(self):
        user = make_user()
        book = make_book(created_by=user)
        user.delete()
        book.refresh_from_db()
        self.assertIsNone(book.created_by)


class FormTests(TestCase):
    def setUp(self):
        self.author = Author.objects.create(name='Frank Herbert')
        self.genre = Genre.objects.create(name='Science fiction')

    def book_data(self, **overrides):
        data = {
            'title': 'Dune',
            'authors': [self.author.pk],
            'genres': [self.genre.pk],
            'publication_year': 1965,
            'pages': 412,
            'isbn': VALID_ISBN13,
            'description': 'Desert planet.',
        }
        data.update(overrides)
        return data

    def test_valid_book_form(self):
        form = BookForm(data=self.book_data())
        self.assertTrue(form.is_valid(), form.errors)

    def test_book_form_requires_author_and_genre(self):
        form = BookForm(data=self.book_data(authors=[], genres=[]))
        self.assertFalse(form.is_valid())
        self.assertEqual(form.errors['authors'], ['Select at least one author.'])
        self.assertEqual(form.errors['genres'], ['Select at least one genre.'])

    def test_book_form_rejects_bad_isbn_and_future_year(self):
        form = BookForm(data=self.book_data(isbn='123', publication_year=timezone.localdate().year + 5))
        self.assertFalse(form.is_valid())
        self.assertIn('isbn', form.errors)
        self.assertIn('publication_year', form.errors)

    def test_book_form_normalises_title_and_isbn(self):
        form = BookForm(data=self.book_data(title='  Dune   Messiah ', isbn='978-0-261-10221-7'))
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data['title'], 'Dune Messiah')
        self.assertEqual(form.cleaned_data['isbn'], VALID_ISBN13)

    def test_author_form_rejects_duplicate_name_and_birth_date(self):
        Author.objects.create(name='Jane Austen', birth_date='1775-12-16')
        form = AuthorForm(data={'name': 'jane austen', 'birth_date': '1775-12-16'})
        self.assertFalse(form.is_valid())

    def test_genre_form_name_is_case_insensitively_unique(self):
        form = GenreForm(data={'name': 'science FICTION', 'description': ''})
        self.assertFalse(form.is_valid())
        self.assertIn('name', form.errors)

    def test_filter_form_rejects_inverted_year_range(self):
        form = BookFilterForm(data={'year_from': 2000, 'year_to': 1990})
        self.assertFalse(form.is_valid())

    def test_filter_form_rejects_unknown_sort(self):
        form = BookFilterForm(data={'sort': 'created_by__password'})
        self.assertFalse(form.is_valid())
        self.assertIn('sort', form.errors)


class BookListTests(TestCase):
    def setUp(self):
        self.fantasy = Genre.objects.create(name='Fantasy')
        self.crime = Genre.objects.create(name='Crime')
        self.tolkien = Author.objects.create(name='J. R. R. Tolkien')
        self.christie = Author.objects.create(name='Agatha Christie')
        make_book('The Hobbit', authors=[self.tolkien], genres=[self.fantasy], publication_year=1937)
        make_book('Murder on the Orient Express', authors=[self.christie], genres=[self.crime], publication_year=1934)

    def test_catalog_is_public(self):
        response = self.client.get(reverse('catalog:book-list'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'The Hobbit')
        self.assertContains(response, 'Murder on the Orient Express')

    def test_filter_by_genre(self):
        response = self.client.get(reverse('catalog:book-list'), {'genre': self.crime.pk})
        self.assertContains(response, 'Murder on the Orient Express')
        self.assertNotContains(response, 'The Hobbit')

    def test_search_by_author_name(self):
        response = self.client.get(reverse('catalog:book-list'), {'q': 'tolkien'})
        self.assertContains(response, 'The Hobbit')
        self.assertNotContains(response, 'Orient Express')

    def test_sort_by_oldest_published(self):
        response = self.client.get(reverse('catalog:book-list'), {'sort': 'publication_year'})
        titles = [book.title for book in response.context['books']]
        self.assertEqual(titles, ['Murder on the Orient Express', 'The Hobbit'])

    def test_invalid_filters_do_not_break_the_page(self):
        response = self.client.get(reverse('catalog:book-list'), {'genre': 'abc', 'year_from': 'x'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context['books']), 2)

    def test_pagination(self):
        for index in range(15):
            make_book(f'Extra {index:02d}')
        response = self.client.get(reverse('catalog:book-list'))
        self.assertTrue(response.context['is_paginated'])
        self.assertEqual(len(response.context['books']), 12)
        second = self.client.get(reverse('catalog:book-list'), {'page': 2})
        self.assertEqual(second.status_code, 200)

    def test_home_page_shows_latest_books(self):
        response = self.client.get(reverse('core:home'))
        self.assertContains(response, 'The Hobbit')


class BookDetailTests(TestCase):
    def test_detail_page_is_public_and_shows_related_books(self):
        author = Author.objects.create(name='Terry Pratchett')
        book = make_book('Mort', authors=[author], pages=300)
        make_book('Guards! Guards!', authors=[author])
        response = self.client.get(book.get_absolute_url())
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Mort')
        self.assertContains(response, 'Guards! Guards!')
        self.assertContains(response, '10 h')

    def test_missing_book_returns_404(self):
        self.assertEqual(self.client.get(reverse('catalog:book-detail', args=[9999])).status_code, 404)

    def test_edit_links_only_for_allowed_users(self):
        owner = make_user('owner')
        stranger = make_user('stranger')
        book = make_book(created_by=owner)
        url = reverse('catalog:book-update', args=[book.pk])
        self.assertNotContains(self.client.get(book.get_absolute_url()), url)
        self.client.force_login(stranger)
        self.assertNotContains(self.client.get(book.get_absolute_url()), url)
        self.client.force_login(owner)
        self.assertContains(self.client.get(book.get_absolute_url()), url)


class BookCrudTests(TestCase):
    def setUp(self):
        self.owner = make_user('owner')
        self.stranger = make_user('stranger')
        self.librarian = make_user('librarian', LIBRARIANS)
        self.author = Author.objects.create(name='Frank Herbert')
        self.genre = Genre.objects.create(name='Science fiction')

    def post_data(self, **overrides):
        data = {
            'title': 'Dune',
            'authors': [self.author.pk],
            'genres': [self.genre.pk],
            'publication_year': 1965,
            'pages': 412,
            'isbn': VALID_ISBN13,
            'description': '',
        }
        data.update(overrides)
        return data

    def test_anonymous_user_is_sent_to_login(self):
        url = reverse('catalog:book-create')
        response = self.client.get(url)
        self.assertRedirects(response, f"{reverse('accounts:login')}?next={url}")

    def test_member_can_create_book_and_is_redirected(self):
        self.client.force_login(self.owner)
        response = self.client.post(reverse('catalog:book-create'), self.post_data())
        book = Book.objects.get(title='Dune')
        self.assertRedirects(response, book.get_absolute_url())
        self.assertEqual(book.created_by, self.owner)
        self.assertEqual(book.isbn, VALID_ISBN13)

    def test_invalid_book_is_not_saved(self):
        self.client.force_login(self.owner)
        response = self.client.post(reverse('catalog:book-create'), self.post_data(isbn='111'))
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Book.objects.exists())

    def test_owner_can_update_book(self):
        book = make_book(created_by=self.owner)
        self.client.force_login(self.owner)
        response = self.client.post(
            reverse('catalog:book-update', args=[book.pk]),
            self.post_data(title='The Hobbit, Revised', isbn=''),
        )
        self.assertRedirects(response, book.get_absolute_url())
        book.refresh_from_db()
        self.assertEqual(book.title, 'The Hobbit, Revised')

    def test_stranger_cannot_update_or_delete(self):
        book = make_book(created_by=self.owner)
        self.client.force_login(self.stranger)
        self.assertEqual(self.client.get(reverse('catalog:book-update', args=[book.pk])).status_code, 403)
        self.assertEqual(self.client.post(reverse('catalog:book-delete', args=[book.pk])).status_code, 403)
        self.assertTrue(Book.objects.filter(pk=book.pk).exists())

    def test_librarian_can_update_and_delete_any_book(self):
        book = make_book(created_by=self.owner)
        self.client.force_login(self.librarian)
        self.assertEqual(self.client.get(reverse('catalog:book-update', args=[book.pk])).status_code, 200)
        self.client.post(reverse('catalog:book-delete', args=[book.pk]))
        self.assertFalse(Book.objects.filter(pk=book.pk).exists())

    def test_delete_requires_confirmation_page_first(self):
        book = make_book(created_by=self.owner)
        self.client.force_login(self.owner)
        response = self.client.get(reverse('catalog:book-delete', args=[book.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Delete this book?')
        self.assertTrue(Book.objects.filter(pk=book.pk).exists())

    def test_owner_delete_redirects_to_catalog(self):
        book = make_book(created_by=self.owner)
        self.client.force_login(self.owner)
        response = self.client.post(reverse('catalog:book-delete', args=[book.pk]))
        self.assertRedirects(response, reverse('catalog:book-list'))
        self.assertFalse(Book.objects.filter(pk=book.pk).exists())

    def test_delete_form_name_field_is_disabled(self):
        book = make_book(created_by=self.owner)
        self.client.force_login(self.owner)
        response = self.client.get(reverse('catalog:book-delete', args=[book.pk]))
        self.assertTrue(response.context['form'].fields['object_name'].disabled)
        self.assertEqual(response.context['form'].initial['object_name'], 'The Hobbit')


class AuthorAndGenreViewTests(TestCase):
    def setUp(self):
        self.member = make_user('member')
        self.librarian = make_user('librarian', LIBRARIANS)
        self.author = Author.objects.create(name='Ursula K. Le Guin')

    def test_author_list_and_detail_are_public(self):
        make_book('The Dispossessed', authors=[self.author])
        self.assertContains(self.client.get(reverse('catalog:author-list')), 'Ursula K. Le Guin')
        detail = self.client.get(self.author.get_absolute_url())
        self.assertContains(detail, 'The Dispossessed')

    def test_author_search(self):
        Author.objects.create(name='Isaac Asimov')
        response = self.client.get(reverse('catalog:author-list'), {'q': 'asimov'})
        self.assertContains(response, 'Isaac Asimov')
        self.assertNotContains(response, 'Le Guin')

    def test_member_can_add_author(self):
        self.client.force_login(self.member)
        response = self.client.post(reverse('catalog:author-create'), {'name': 'Isaac Asimov'})
        author = Author.objects.get(name='Isaac Asimov')
        self.assertRedirects(response, author.get_absolute_url())

    def test_member_cannot_edit_or_delete_author(self):
        self.client.force_login(self.member)
        self.assertEqual(self.client.get(reverse('catalog:author-update', args=[self.author.pk])).status_code, 403)
        self.assertEqual(self.client.post(reverse('catalog:author-delete', args=[self.author.pk])).status_code, 403)

    def test_librarian_can_edit_and_delete_author(self):
        self.client.force_login(self.librarian)
        url = reverse('catalog:author-update', args=[self.author.pk])
        response = self.client.post(url, {'name': 'Ursula Le Guin'})
        self.assertRedirects(response, self.author.get_absolute_url())
        self.client.post(reverse('catalog:author-delete', args=[self.author.pk]))
        self.assertFalse(Author.objects.filter(pk=self.author.pk).exists())

    def test_genre_list_shows_book_counts(self):
        genre = Genre.objects.create(name='Fantasy')
        make_book('One', genres=[genre])
        make_book('Two', genres=[genre])
        response = self.client.get(reverse('catalog:genre-list'))
        self.assertEqual(response.context['genres'][0].book_count, 2)

    def test_only_librarian_can_manage_genres(self):
        self.client.force_login(self.member)
        self.assertEqual(self.client.get(reverse('catalog:genre-create')).status_code, 403)
        self.client.force_login(self.librarian)
        response = self.client.post(reverse('catalog:genre-create'), {'name': 'Horror', 'description': ''})
        self.assertRedirects(response, reverse('catalog:genre-list'))
        self.assertTrue(Genre.objects.filter(name='Horror').exists())

    def test_genre_delete_by_librarian(self):
        genre = Genre.objects.create(name='Horror')
        self.client.force_login(self.librarian)
        response = self.client.post(reverse('catalog:genre-delete', args=[genre.pk]))
        self.assertRedirects(response, reverse('catalog:genre-list'))
        self.assertFalse(Genre.objects.filter(pk=genre.pk).exists())

    def test_navigation_links_to_catalog_pages(self):
        response = self.client.get(reverse('core:home'))
        for name in ('catalog:book-list', 'catalog:author-list', 'catalog:genre-list'):
            self.assertContains(response, f'href="{reverse(name)}"')


class TemplateTagTests(TestCase):
    def test_reading_time_filter(self):
        self.assertEqual(reading_time(20), '40 min')
        self.assertEqual(reading_time(30), '1 h')
        self.assertEqual(reading_time(310), '10 h 20 min')
        self.assertEqual(reading_time(0), '')
        self.assertEqual(reading_time(None), '')

    def test_star_rating_tag(self):
        html = star_rating(3.6)
        self.assertIn('★★★★☆', html)
        self.assertIn('3.6 out of 5', html)
        self.assertIn('☆' * 5, star_rating(None))

    def test_latest_books_inclusion_tag(self):
        make_book('Fresh Arrival')
        template = Template('{% load catalog_tags %}{% latest_books 3 %}')
        self.assertIn('Fresh Arrival', template.render(Context({})))
