from datetime import timedelta

from django.contrib.auth.models import Group
from django.db import IntegrityError, transaction
from django.template import Context, Template
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.groups import MEMBERS
from accounts.models import AppUser
from catalog.models import Author, Book, Genre
from library.forms import LibraryFilterForm, ReadingListEntryForm
from library.models import ReadingListEntry
from library.templatetags.library_tags import status_badge

PASSWORD = 'Str0ng-Passw0rd!'
Status = ReadingListEntry.Status


def make_user(username='reader'):
    user = AppUser.objects.create_user(username=username, email=f'{username}@example.com', password=PASSWORD)
    user.groups.add(Group.objects.get(name=MEMBERS))
    return user


def make_book(title='The Hobbit'):
    book = Book.objects.create(title=title)
    book.authors.set([Author.objects.get_or_create(name='J. R. R. Tolkien')[0]])
    book.genres.set([Genre.objects.get_or_create(name='Fantasy')[0]])
    return book


def make_entry(user, book, status=Status.WANT_TO_READ, **extra):
    return ReadingListEntry.objects.create(user=user, book=book, status=status, **extra)


class ReadingListEntryModelTests(TestCase):
    def setUp(self):
        self.reader = make_user()
        self.book = make_book()

    def test_default_status_and_str(self):
        entry = make_entry(self.reader, self.book)
        self.assertEqual(entry.status, Status.WANT_TO_READ)
        self.assertEqual(str(entry), 'The Hobbit (Want to read)')
        self.assertFalse(entry.is_read)
        self.assertEqual(entry.get_absolute_url(), reverse('library:my-library'))

    def test_one_entry_per_user_and_book(self):
        make_entry(self.reader, self.book)
        with self.assertRaises(IntegrityError), transaction.atomic():
            make_entry(self.reader, self.book, Status.READ)

    def test_finish_date_requires_read_status(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            make_entry(self.reader, self.book, Status.READING, finished_on=timezone.localdate())

    def test_read_entry_can_have_a_finish_date(self):
        entry = make_entry(self.reader, self.book, Status.READ, finished_on=timezone.localdate())
        self.assertTrue(entry.is_read)

    def test_status_counts_include_empty_statuses(self):
        make_entry(self.reader, self.book, Status.READING)
        make_entry(self.reader, make_book('Dune'), Status.READING)
        make_entry(self.reader, make_book('Emma'), Status.READ)
        counts = ReadingListEntry.objects.for_user(self.reader).status_counts()
        self.assertEqual(counts, {Status.WANT_TO_READ: 0, Status.READING: 2, Status.READ: 1})

    def test_for_user_and_with_status(self):
        other = make_user('other')
        mine = make_entry(self.reader, self.book, Status.READ)
        make_entry(other, self.book, Status.READ)
        self.assertEqual(list(ReadingListEntry.objects.for_user(self.reader).with_status(Status.READ)), [mine])

    def test_deleting_the_book_or_user_removes_entries(self):
        make_entry(self.reader, self.book)
        self.book.delete()
        self.assertEqual(ReadingListEntry.objects.count(), 0)
        book = make_book('Other')
        make_entry(self.reader, book)
        self.reader.delete()
        self.assertEqual(ReadingListEntry.objects.count(), 0)


class ReadingListEntryFormTests(TestCase):
    def setUp(self):
        self.reader = make_user()
        self.book = make_book()

    def form(self, **data):
        payload = {'status': Status.READING, 'finished_on': '', 'note': ''}
        payload.update(data)
        return ReadingListEntryForm(payload, user=self.reader, book=self.book)

    def test_valid_form_saves_for_the_user_and_book(self):
        form = self.form()
        self.assertTrue(form.is_valid(), form.errors)
        entry = form.save()
        self.assertEqual((entry.user, entry.book, entry.status), (self.reader, self.book, Status.READING))

    def test_read_without_date_defaults_to_today(self):
        form = self.form(status=Status.READ)
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.save().finished_on, timezone.localdate())

    def test_date_is_cleared_when_not_read(self):
        form = self.form(status=Status.READING, finished_on='2026-01-01')
        self.assertTrue(form.is_valid(), form.errors)
        self.assertIsNone(form.save().finished_on)

    def test_future_date_is_rejected(self):
        tomorrow = (timezone.localdate() + timedelta(days=1)).isoformat()
        form = self.form(status=Status.READ, finished_on=tomorrow)
        self.assertFalse(form.is_valid())
        self.assertEqual(form.errors['finished_on'], ['The finish date cannot be in the future.'])

    def test_invalid_date_and_status_are_rejected(self):
        self.assertFalse(self.form(finished_on='not-a-date').is_valid())
        self.assertFalse(self.form(status='finished').is_valid())

    def test_note_whitespace_is_normalised(self):
        form = self.form(note='  borrowed   from   Ann ')
        form.is_valid()
        self.assertEqual(form.cleaned_data['note'], 'borrowed from Ann')

    def test_duplicate_entry_is_rejected(self):
        make_entry(self.reader, self.book)
        form = self.form()
        self.assertFalse(form.is_valid())
        self.assertEqual(form.non_field_errors(), ['This book is already in your library.'])

    def test_editing_existing_entry_is_allowed(self):
        entry = make_entry(self.reader, self.book)
        form = ReadingListEntryForm({'status': Status.READ, 'finished_on': '', 'note': ''}, instance=entry)
        self.assertTrue(form.is_valid(), form.errors)

    def test_filter_form_accepts_only_known_statuses(self):
        self.assertTrue(LibraryFilterForm({'status': 'read'}).is_valid())
        self.assertFalse(LibraryFilterForm({'status': 'nope'}).is_valid())


class MyLibraryViewTests(TestCase):
    def setUp(self):
        self.reader = make_user()
        self.want = make_entry(self.reader, make_book('Wanted'), Status.WANT_TO_READ)
        self.reading = make_entry(self.reader, make_book('Now'), Status.READING)
        self.done = make_entry(self.reader, make_book('Done'), Status.READ, finished_on=timezone.localdate())
        self.url = reverse('library:my-library')

    def test_requires_login(self):
        self.assertRedirects(self.client.get(self.url), f"{reverse('accounts:login')}?next={self.url}")

    def test_lists_all_own_entries_with_counts(self):
        self.client.login(username='reader', password=PASSWORD)
        response = self.client.get(self.url)
        self.assertEqual(response.context['total_count'], 3)
        self.assertEqual(len(response.context['entries']), 3)
        self.assertEqual(response.context['status_counts'][Status.READ], 1)

    def test_filters_by_status(self):
        self.client.login(username='reader', password=PASSWORD)
        response = self.client.get(self.url, {'status': 'reading'})
        self.assertEqual(list(response.context['entries']), [self.reading])
        self.assertEqual(response.context['current_status'], 'reading')

    def test_unknown_status_shows_everything(self):
        self.client.login(username='reader', password=PASSWORD)
        response = self.client.get(self.url, {'status': 'bogus'})
        self.assertEqual(len(response.context['entries']), 3)

    def test_does_not_show_other_users_entries(self):
        make_entry(make_user('other'), make_book('Secret'))
        self.client.login(username='reader', password=PASSWORD)
        self.assertNotContains(self.client.get(self.url), 'Secret')

    def test_empty_library_message(self):
        make_user('newbie')
        self.client.login(username='newbie', password=PASSWORD)
        self.assertContains(self.client.get(self.url), 'Your library is empty')

    def test_constant_number_of_queries(self):
        for index in range(8):
            make_entry(self.reader, make_book(f'Extra {index}'))
        self.client.login(username='reader', password=PASSWORD)
        self.client.get(self.url)
        with self.assertNumQueries(7):
            self.client.get(self.url)


class EntryCreateViewTests(TestCase):
    def setUp(self):
        self.reader = make_user()
        self.book = make_book()
        self.url = reverse('library:entry-create', kwargs={'book_pk': self.book.pk})

    def test_anonymous_is_redirected_to_login(self):
        self.assertRedirects(self.client.get(self.url), f"{reverse('accounts:login')}?next={self.url}")

    def test_user_without_permission_gets_403(self):
        make_user('nogroup').groups.clear()
        self.client.login(username='nogroup', password=PASSWORD)
        self.assertEqual(self.client.get(self.url).status_code, 403)

    def test_form_renders(self):
        self.client.login(username='reader', password=PASSWORD)
        response = self.client.get(self.url)
        self.assertContains(response, 'Add to my library')
        self.assertContains(response, 'The Hobbit')

    def test_adds_book_to_library(self):
        self.client.login(username='reader', password=PASSWORD)
        response = self.client.post(self.url, {'status': 'reading', 'finished_on': '', 'note': 'Chapter 3'}, follow=True)
        self.assertRedirects(response, reverse('library:my-library'))
        entry = ReadingListEntry.objects.get()
        self.assertEqual((entry.user, entry.book, entry.note), (self.reader, self.book, 'Chapter 3'))
        self.assertContains(response, 'added to your library')

    def test_invalid_post_shows_errors(self):
        self.client.login(username='reader', password=PASSWORD)
        response = self.client.post(self.url, {'status': 'weird', 'finished_on': '', 'note': ''})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(ReadingListEntry.objects.count(), 0)

    def test_existing_entry_redirects_to_update(self):
        entry = make_entry(self.reader, self.book)
        self.client.login(username='reader', password=PASSWORD)
        edit_url = reverse('library:entry-update', kwargs={'pk': entry.pk})
        self.assertRedirects(self.client.get(self.url), edit_url)
        self.assertRedirects(self.client.post(self.url, {'status': 'read'}), edit_url)
        self.assertEqual(ReadingListEntry.objects.count(), 1)

    def test_unknown_book_is_404(self):
        self.client.login(username='reader', password=PASSWORD)
        self.assertEqual(self.client.get(reverse('library:entry-create', kwargs={'book_pk': 999})).status_code, 404)


class EntryUpdateDeleteStatusViewTests(TestCase):
    def setUp(self):
        self.reader = make_user()
        self.other = make_user('other')
        self.book = make_book()
        self.entry = make_entry(self.reader, self.book)
        self.update_url = reverse('library:entry-update', kwargs={'pk': self.entry.pk})
        self.delete_url = reverse('library:entry-delete', kwargs={'pk': self.entry.pk})

    def login(self, username='reader'):
        self.client.login(username=username, password=PASSWORD)

    def test_owner_updates_status(self):
        self.login()
        response = self.client.post(self.update_url, {'status': 'read', 'finished_on': '2026-11-01', 'note': ''}, follow=True)
        self.assertRedirects(response, reverse('library:my-library'))
        self.entry.refresh_from_db()
        self.assertEqual(self.entry.status, Status.READ)
        self.assertEqual(self.entry.finished_on.isoformat(), '2026-11-01')

    def test_update_page_shows_current_values(self):
        self.login()
        response = self.client.get(self.update_url)
        self.assertContains(response, 'Update reading status')
        self.assertEqual(response.context['form'].initial['status'], Status.WANT_TO_READ)

    def test_other_users_cannot_touch_the_entry(self):
        self.login('other')
        self.assertEqual(self.client.get(self.update_url).status_code, 403)
        self.assertEqual(self.client.post(self.delete_url).status_code, 403)
        self.assertEqual(
            self.client.post(reverse('library:entry-status', kwargs={'pk': self.entry.pk, 'status': 'read'})).status_code,
            404,
        )
        self.assertTrue(ReadingListEntry.objects.filter(pk=self.entry.pk).exists())

    def test_anonymous_is_redirected(self):
        self.assertEqual(self.client.get(self.update_url).status_code, 302)
        self.assertEqual(self.client.get(self.delete_url).status_code, 302)

    def test_delete_flow(self):
        self.login()
        self.assertContains(self.client.get(self.delete_url), 'Remove this book from your library?')
        response = self.client.post(self.delete_url, follow=True)
        self.assertRedirects(response, reverse('library:my-library'))
        self.assertContains(response, 'removed from your library')
        self.assertEqual(ReadingListEntry.objects.count(), 0)
        self.assertTrue(Book.objects.filter(pk=self.book.pk).exists())

    def test_quick_status_change_sets_finish_date_for_read(self):
        self.login()
        url = reverse('library:entry-status', kwargs={'pk': self.entry.pk, 'status': 'read'})
        self.client.post(url)
        self.entry.refresh_from_db()
        self.assertEqual((self.entry.status, self.entry.finished_on), (Status.READ, timezone.localdate()))
        self.client.post(reverse('library:entry-status', kwargs={'pk': self.entry.pk, 'status': 'reading'}))
        self.entry.refresh_from_db()
        self.assertEqual((self.entry.status, self.entry.finished_on), (Status.READING, None))

    def test_quick_status_rejects_unknown_status(self):
        self.login()
        response = self.client.post(reverse('library:entry-status', kwargs={'pk': self.entry.pk, 'status': 'bogus'}))
        self.assertRedirects(response, reverse('library:my-library'))
        self.entry.refresh_from_db()
        self.assertEqual(self.entry.status, Status.WANT_TO_READ)

    def test_quick_status_requires_post_and_login(self):
        url = reverse('library:entry-status', kwargs={'pk': self.entry.pk, 'status': 'read'})
        self.assertEqual(self.client.post(url).status_code, 302)
        self.login()
        self.assertEqual(self.client.get(url).status_code, 405)

    def test_next_parameter_only_allows_local_urls(self):
        self.login()
        url = reverse('library:entry-status', kwargs={'pk': self.entry.pk, 'status': 'reading'})
        response = self.client.post(url, {'next': 'https://evil.example.com/'})
        self.assertRedirects(response, reverse('library:my-library'))
        response = self.client.post(url, {'next': reverse('catalog:book-list')})
        self.assertRedirects(response, reverse('catalog:book-list'))


class LibraryIntegrationTests(TestCase):
    def setUp(self):
        self.reader = make_user()
        self.book = make_book()

    def test_book_page_has_no_box_for_anonymous_users(self):
        self.assertNotContains(self.client.get(self.book.get_absolute_url()), 'Add to my library')

    def test_book_page_offers_to_add(self):
        self.client.login(username='reader', password=PASSWORD)
        response = self.client.get(self.book.get_absolute_url())
        self.assertContains(response, 'Add to my library')

    def test_book_page_shows_current_status(self):
        make_entry(self.reader, self.book, Status.READING)
        self.client.login(username='reader', password=PASSWORD)
        response = self.client.get(self.book.get_absolute_url())
        self.assertContains(response, 'Currently reading')
        self.assertNotContains(response, 'Add to my library')

    def test_navbar_menu_links_to_library(self):
        self.client.login(username='reader', password=PASSWORD)
        self.assertContains(self.client.get(reverse('core:home')), reverse('library:my-library'))

    def test_status_badge_classes(self):
        self.assertEqual(status_badge(Status.READ), 'text-bg-success')
        self.assertEqual(status_badge(Status.READING), 'text-bg-warning')
        self.assertEqual(status_badge('x'), 'text-bg-light')

    def test_library_box_tag_renders_standalone(self):
        make_entry(self.reader, self.book, Status.READ)
        template = Template('{% load library_tags %}{% library_box book %}')
        html = template.render(Context({'book': self.book, 'user': self.reader, 'perms': None}))
        self.assertIn('Read', html)
