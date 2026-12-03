from datetime import timedelta

from django.contrib.auth.models import Group
from django.db import IntegrityError, connection, transaction
from django.template import Context, Template
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from accounts.groups import MODERATORS
from accounts.models import AppUser
from catalog.models import Author, Book, Genre
from clubs.forms import BookPollForm, ClubFilterForm, ClubForm, MeetingForm, VoteForm
from clubs.models import BookPoll, Club, Meeting, Membership, PollOption, Vote
from clubs.templatetags.club_tags import percent_of

PASSWORD = 'Str0ng-Passw0rd!'


def make_user(username='reader', group=None):
    user = AppUser.objects.create_user(username=username, email=f'{username}@example.com', password=PASSWORD)
    if group:
        user.groups.add(Group.objects.get(name=group))
    return user


def make_book(title):
    book = Book.objects.create(title=title)
    book.authors.set([Author.objects.get_or_create(name='Some Author')[0]])
    book.genres.set([Genre.objects.get_or_create(name='Fiction')[0]])
    return book


def make_club(owner, name='Night Readers', is_private=False, books=()):
    club = Club.objects.create(name=name, owner=owner, is_private=is_private)
    club.books.set(books)
    return club


def future(days=3):
    return timezone.now() + timedelta(days=days)


def make_meeting(club, title='First meeting', starts_at=None, **extra):
    extra.setdefault('location', 'Central Library')
    return Meeting.objects.create(club=club, title=title, starts_at=starts_at or future(), **extra)


def make_poll(club, books, closes_at=None, question='What next?'):
    poll = BookPoll.objects.create(club=club, question=question, closes_at=closes_at or future())
    for book in books:
        PollOption.objects.create(poll=poll, book=book)
    return poll


def local_input(moment):
    return moment.strftime('%Y-%m-%dT%H:%M')


class ClubModelTests(TestCase):
    def setUp(self):
        self.owner = make_user('owner')
        self.reader = make_user('reader')

    def test_owner_membership_is_created_automatically(self):
        club = make_club(self.owner)
        membership = club.memberships.get(user=self.owner)
        self.assertTrue(membership.is_owner)
        self.assertTrue(membership.is_active)

    def test_membership_is_unique_per_club_and_user(self):
        club = make_club(self.owner)
        Membership.objects.create(club=club, user=self.reader)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Membership.objects.create(club=club, user=self.reader)

    def test_member_count_ignores_pending_requests(self):
        club = make_club(self.owner)
        Membership.objects.create(club=club, user=self.reader, status=Membership.Status.PENDING)
        annotated = Club.objects.with_member_count().get(pk=club.pk)
        self.assertEqual(annotated.member_count, 1)

    def test_for_member_returns_only_active_clubs(self):
        joined = make_club(self.owner, 'Joined')
        waiting = make_club(self.owner, 'Waiting', is_private=True)
        Membership.objects.create(club=joined, user=self.reader)
        Membership.objects.create(club=waiting, user=self.reader, status=Membership.Status.PENDING)
        self.assertEqual(list(Club.objects.for_member(self.reader)), [joined])

    def test_private_club_visibility_rules(self):
        club = make_club(self.owner, is_private=True)
        Membership.objects.create(club=club, user=self.reader, status=Membership.Status.PENDING)
        self.assertTrue(club.can_be_viewed_by(self.owner))
        self.assertFalse(club.can_be_viewed_by(self.reader))
        club.get_membership(self.reader).approve()
        self.assertTrue(club.can_be_viewed_by(self.reader))

    def test_moderator_can_manage_any_club(self):
        club = make_club(self.owner)
        moderator = make_user('moderator', MODERATORS)
        self.assertTrue(club.can_be_managed_by(moderator))
        self.assertFalse(club.can_be_managed_by(self.reader))

    def test_meeting_requires_a_location_or_link(self):
        club = make_club(self.owner)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Meeting.objects.create(club=club, title='Nowhere', starts_at=future())

    def test_upcoming_and_past_meetings(self):
        club = make_club(self.owner)
        coming = make_meeting(club, 'Coming', future())
        gone = make_meeting(club, 'Gone', timezone.now() - timedelta(days=2))
        self.assertEqual(list(club.meetings.upcoming()), [coming])
        self.assertEqual(list(club.meetings.past()), [gone])
        self.assertTrue(coming.is_upcoming)
        self.assertFalse(gone.is_upcoming)

    def test_poll_open_and_closed_states(self):
        club = make_club(self.owner)
        books = [make_book('One'), make_book('Two')]
        poll = make_poll(club, books)
        self.assertTrue(poll.is_open)
        poll.close()
        self.assertFalse(poll.is_open)
        expired = make_poll(club, books, timezone.now() - timedelta(hours=1), 'Old')
        self.assertFalse(expired.is_open)
        self.assertEqual(list(BookPoll.objects.open()), [])

    def test_one_vote_per_user_per_poll(self):
        club = make_club(self.owner)
        poll = make_poll(club, [make_book('One'), make_book('Two')])
        first, second = poll.poll_options.all()
        Vote.objects.create(option=first, user=self.owner)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Vote.objects.create(option=second, user=self.owner)

    def test_vote_sets_poll_from_option(self):
        club = make_club(self.owner)
        poll = make_poll(club, [make_book('One'), make_book('Two')])
        vote = Vote.objects.create(option=poll.poll_options.first(), user=self.owner)
        self.assertEqual(vote.poll_id, poll.pk)

    def test_poll_winner_and_results(self):
        club = make_club(self.owner)
        poll = make_poll(club, [make_book('One'), make_book('Two')])
        self.assertIsNone(poll.winner())
        one, two = poll.poll_options.all()
        Vote.objects.create(option=two, user=self.owner)
        Vote.objects.create(option=two, user=make_user('a'))
        Vote.objects.create(option=one, user=make_user('b'))
        self.assertEqual(poll.winner(), two)
        self.assertEqual(poll.total_votes, 3)

    def test_book_can_only_appear_once_in_a_poll(self):
        club = make_club(self.owner)
        book = make_book('One')
        poll = make_poll(club, [book])
        with self.assertRaises(IntegrityError), transaction.atomic():
            PollOption.objects.create(poll=poll, book=book)


class ClubFormTests(TestCase):
    def setUp(self):
        self.owner = make_user('owner')
        self.club = make_club(self.owner, books=[make_book('One'), make_book('Two')])

    def test_club_name_must_be_unique_ignoring_case(self):
        form = ClubForm(data={'name': 'night READERS'})
        self.assertFalse(form.is_valid())
        self.assertIn('name', form.errors)

    def test_club_form_allows_keeping_own_name_when_editing(self):
        form = ClubForm(data={'name': 'Night Readers'}, instance=self.club)
        self.assertTrue(form.is_valid(), form.errors)

    def test_club_name_minimum_length(self):
        self.assertFalse(ClubForm(data={'name': 'ab'}).is_valid())

    def test_meeting_form_club_field_is_disabled(self):
        form = MeetingForm(club=self.club)
        self.assertTrue(form.fields['club'].disabled)
        self.assertEqual(list(form.fields['book'].queryset), list(self.club.books.all()))

    def meeting_data(self, **overrides):
        data = {'title': 'Chapter talk', 'starts_at': local_input(future()), 'location': 'Library'}
        data.update(overrides)
        return data

    def test_meeting_form_accepts_valid_data(self):
        form = MeetingForm(data=self.meeting_data(), club=self.club)
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data['club'], self.club)

    def test_meeting_form_rejects_past_date(self):
        past = local_input(timezone.now() - timedelta(days=1))
        form = MeetingForm(data=self.meeting_data(starts_at=past), club=self.club)
        self.assertFalse(form.is_valid())
        self.assertIn('starts_at', form.errors)

    def test_meeting_form_needs_location_or_link(self):
        form = MeetingForm(data=self.meeting_data(location=''), club=self.club)
        self.assertFalse(form.is_valid())
        self.assertIn('Add a location, an online link, or both.', form.non_field_errors())

    def test_meeting_form_accepts_online_only(self):
        form = MeetingForm(
            data=self.meeting_data(location='', online_link='https://meet.example.com/room'),
            club=self.club,
        )
        self.assertTrue(form.is_valid(), form.errors)

    def test_meeting_form_rejects_book_outside_shelf(self):
        outsider = make_book('Elsewhere')
        form = MeetingForm(data=self.meeting_data(book=outsider.pk), club=self.club)
        self.assertFalse(form.is_valid())
        self.assertIn('book', form.errors)

    def test_editing_a_past_meeting_keeps_its_date(self):
        meeting = make_meeting(self.club, 'Old', timezone.now() - timedelta(days=5))
        data = {
            'title': 'Old, renamed',
            'starts_at': local_input(meeting.starts_at),
            'location': meeting.location,
        }
        form = MeetingForm(data=data, instance=meeting)
        self.assertTrue(form.is_valid(), form.errors)

    def poll_data(self, books, **overrides):
        data = {'question': 'What next?', 'closes_at': local_input(future()), 'options': [b.pk for b in books]}
        data.update(overrides)
        return data

    def test_poll_form_needs_at_least_two_books(self):
        book = self.club.books.first()
        form = BookPollForm(data=self.poll_data([book]), club=self.club, user=self.owner)
        self.assertFalse(form.is_valid())
        self.assertIn('options', form.errors)

    def test_poll_form_rejects_books_not_on_shelf(self):
        outsider = make_book('Elsewhere')
        books = list(self.club.books.all()) + [outsider]
        form = BookPollForm(data=self.poll_data(books), club=self.club, user=self.owner)
        self.assertFalse(form.is_valid())

    def test_poll_form_rejects_closing_in_the_past(self):
        past = local_input(timezone.now() - timedelta(hours=2))
        form = BookPollForm(data=self.poll_data(self.club.books.all(), closes_at=past), club=self.club, user=self.owner)
        self.assertFalse(form.is_valid())
        self.assertIn('closes_at', form.errors)

    def test_poll_form_creates_poll_with_options(self):
        form = BookPollForm(data=self.poll_data(self.club.books.all()), club=self.club, user=self.owner)
        self.assertTrue(form.is_valid(), form.errors)
        poll = form.save()
        self.assertEqual(poll.poll_options.count(), 2)
        self.assertEqual(poll.created_by, self.owner)
        self.assertEqual(poll.club, self.club)

    def test_vote_form_only_accepts_options_of_the_poll(self):
        poll = make_poll(self.club, self.club.books.all())
        other_poll = make_poll(self.club, self.club.books.all(), question='Another')
        foreign = other_poll.poll_options.first()
        self.assertFalse(VoteForm(data={'option': foreign.pk}, poll=poll).is_valid())
        self.assertTrue(VoteForm(data={'option': poll.poll_options.first().pk}, poll=poll).is_valid())

    def test_club_filter_form_rejects_unknown_sort(self):
        self.assertFalse(ClubFilterForm(data={'sort': 'owner__password'}).is_valid())


class ClubListAndDetailTests(TestCase):
    def setUp(self):
        self.owner = make_user('owner')
        self.reader = make_user('reader')
        self.public = make_club(self.owner, 'Public Club')
        self.private = make_club(self.owner, 'Secret Club', is_private=True)

    def test_list_is_public_and_shows_member_counts(self):
        response = self.client.get(reverse('clubs:club-list'))
        self.assertContains(response, 'Public Club')
        self.assertContains(response, 'Secret Club')
        counts = {club.name: club.member_count for club in response.context['clubs']}
        self.assertEqual(counts['Public Club'], 1)

    def test_filter_by_visibility_and_search(self):
        response = self.client.get(reverse('clubs:club-list'), {'visibility': 'private'})
        self.assertContains(response, 'Secret Club')
        self.assertNotContains(response, 'Public Club')
        response = self.client.get(reverse('clubs:club-list'), {'q': 'public'})
        self.assertNotContains(response, 'Secret Club')

    def test_my_clubs_filter(self):
        Membership.objects.create(club=self.public, user=self.reader)
        self.client.force_login(self.reader)
        response = self.client.get(reverse('clubs:club-list'), {'mine': 'on'})
        self.assertEqual([club.name for club in response.context['clubs']], ['Public Club'])

    def test_invalid_filters_do_not_break_the_list(self):
        response = self.client.get(reverse('clubs:club-list'), {'sort': 'bad', 'visibility': 'x'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context['clubs']), 2)

    def test_public_club_detail_shows_content_to_anonymous(self):
        make_meeting(self.public, 'Open meeting')
        response = self.client.get(self.public.get_absolute_url())
        self.assertContains(response, 'Open meeting')
        self.assertTrue(response.context['can_view_content'])

    def test_private_club_detail_hides_content_from_outsiders(self):
        make_meeting(self.private, 'Secret meeting')
        response = self.client.get(self.private.get_absolute_url())
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, 'Secret meeting')
        self.assertContains(response, 'This is a private club.')

    def test_private_club_content_visible_to_owner(self):
        make_meeting(self.private, 'Secret meeting')
        self.client.force_login(self.owner)
        self.assertContains(self.client.get(self.private.get_absolute_url()), 'Secret meeting')

    def test_home_page_lists_public_clubs_only(self):
        response = self.client.get(reverse('core:home'))
        self.assertContains(response, 'Public Club')
        self.assertNotContains(response, 'Secret Club')

    def test_navigation_links_to_clubs(self):
        response = self.client.get(reverse('core:home'))
        self.assertContains(response, f'href="{reverse("clubs:club-list")}"')


class ClubCrudTests(TestCase):
    def setUp(self):
        self.owner = make_user('owner')
        self.stranger = make_user('stranger')
        self.moderator = make_user('moderator', MODERATORS)

    def test_anonymous_user_is_sent_to_login(self):
        url = reverse('clubs:club-create')
        self.assertRedirects(self.client.get(url), f"{reverse('accounts:login')}?next={url}")

    def test_member_creates_club_and_becomes_owner(self):
        book = make_book('One')
        self.client.force_login(self.owner)
        response = self.client.post(reverse('clubs:club-create'), {
            'name': 'Fresh Club', 'description': 'Hello', 'books': [book.pk],
        })
        club = Club.objects.get(name='Fresh Club')
        self.assertRedirects(response, club.get_absolute_url())
        self.assertEqual(club.owner, self.owner)
        self.assertTrue(club.memberships.get(user=self.owner).is_owner)
        self.assertEqual(list(club.books.all()), [book])

    def test_owner_updates_club(self):
        club = make_club(self.owner)
        self.client.force_login(self.owner)
        response = self.client.post(reverse('clubs:club-update', args=[club.pk]), {'name': 'Renamed'})
        self.assertRedirects(response, club.get_absolute_url())
        club.refresh_from_db()
        self.assertEqual(club.name, 'Renamed')

    def test_stranger_cannot_update_or_delete(self):
        club = make_club(self.owner)
        self.client.force_login(self.stranger)
        self.assertEqual(self.client.get(reverse('clubs:club-update', args=[club.pk])).status_code, 403)
        self.assertEqual(self.client.post(reverse('clubs:club-delete', args=[club.pk])).status_code, 403)
        self.assertTrue(Club.objects.filter(pk=club.pk).exists())

    def test_moderator_can_edit_and_delete_any_club(self):
        club = make_club(self.owner)
        self.client.force_login(self.moderator)
        self.assertEqual(self.client.get(reverse('clubs:club-update', args=[club.pk])).status_code, 200)
        self.client.post(reverse('clubs:club-delete', args=[club.pk]))
        self.assertFalse(Club.objects.filter(pk=club.pk).exists())

    def test_delete_needs_confirmation_and_redirects_to_list(self):
        club = make_club(self.owner)
        self.client.force_login(self.owner)
        page = self.client.get(reverse('clubs:club-delete', args=[club.pk]))
        self.assertContains(page, 'Delete this club?')
        self.assertTrue(page.context['form'].fields['object_name'].disabled)
        self.assertTrue(Club.objects.filter(pk=club.pk).exists())
        response = self.client.post(reverse('clubs:club-delete', args=[club.pk]))
        self.assertRedirects(response, reverse('clubs:club-list'))


class MembershipFlowTests(TestCase):
    def setUp(self):
        self.owner = make_user('owner')
        self.reader = make_user('reader')
        self.public = make_club(self.owner, 'Public Club')
        self.private = make_club(self.owner, 'Secret Club', is_private=True)

    def test_joining_public_club_is_instant(self):
        self.client.force_login(self.reader)
        response = self.client.post(reverse('clubs:club-join', args=[self.public.pk]))
        self.assertRedirects(response, self.public.get_absolute_url())
        self.assertTrue(self.public.is_active_member(self.reader))

    def test_joining_private_club_creates_pending_request(self):
        self.client.force_login(self.reader)
        self.client.post(reverse('clubs:club-join', args=[self.private.pk]))
        membership = self.private.get_membership(self.reader)
        self.assertEqual(membership.status, Membership.Status.PENDING)
        self.assertFalse(self.private.can_be_viewed_by(self.reader))

    def test_joining_twice_does_not_duplicate(self):
        self.client.force_login(self.reader)
        for _ in range(2):
            self.client.post(reverse('clubs:club-join', args=[self.public.pk]))
        self.assertEqual(self.public.memberships.filter(user=self.reader).count(), 1)

    def test_join_requires_post_and_login(self):
        url = reverse('clubs:club-join', args=[self.public.pk])
        self.assertEqual(self.client.post(url).status_code, 302)
        self.client.force_login(self.reader)
        self.assertEqual(self.client.get(url).status_code, 405)

    def test_leaving_club(self):
        Membership.objects.create(club=self.public, user=self.reader)
        self.client.force_login(self.reader)
        self.client.post(reverse('clubs:club-leave', args=[self.public.pk]))
        self.assertIsNone(self.public.get_membership(self.reader))

    def test_owner_cannot_leave(self):
        self.client.force_login(self.owner)
        self.client.post(reverse('clubs:club-leave', args=[self.public.pk]))
        self.assertTrue(self.public.is_active_member(self.owner))

    def test_owner_approves_request(self):
        membership = Membership.objects.create(club=self.private, user=self.reader, status=Membership.Status.PENDING)
        self.client.force_login(self.owner)
        response = self.client.post(reverse('clubs:membership-approve', args=[membership.pk]))
        self.assertRedirects(response, self.private.get_absolute_url())
        membership.refresh_from_db()
        self.assertTrue(membership.is_active)

    def test_stranger_cannot_approve_or_remove(self):
        membership = Membership.objects.create(club=self.private, user=self.reader, status=Membership.Status.PENDING)
        outsider = make_user('outsider')
        self.client.force_login(outsider)
        self.assertEqual(self.client.post(reverse('clubs:membership-approve', args=[membership.pk])).status_code, 403)
        self.assertEqual(self.client.post(reverse('clubs:membership-remove', args=[membership.pk])).status_code, 403)

    def test_owner_removes_member_but_not_self(self):
        membership = Membership.objects.create(club=self.public, user=self.reader)
        self.client.force_login(self.owner)
        self.client.post(reverse('clubs:membership-remove', args=[membership.pk]))
        self.assertIsNone(self.public.get_membership(self.reader))
        owner_membership = self.public.get_membership(self.owner)
        self.client.post(reverse('clubs:membership-remove', args=[owner_membership.pk]))
        self.assertTrue(self.public.is_active_member(self.owner))

    def test_pending_requests_are_listed_for_the_owner_only(self):
        Membership.objects.create(club=self.private, user=self.reader, status=Membership.Status.PENDING)
        self.client.force_login(self.owner)
        self.assertContains(self.client.get(self.private.get_absolute_url()), 'Join requests')
        self.client.force_login(self.reader)
        self.assertNotContains(self.client.get(self.private.get_absolute_url()), 'Join requests')


class MeetingViewTests(TestCase):
    def setUp(self):
        self.owner = make_user('owner')
        self.member = make_user('member')
        self.club = make_club(self.owner, books=[make_book('One')])
        Membership.objects.create(club=self.club, user=self.member)

    def post_data(self, **overrides):
        data = {'title': 'Book talk', 'starts_at': local_input(future()), 'location': 'Library'}
        data.update(overrides)
        return data

    def test_owner_schedules_meeting(self):
        self.client.force_login(self.owner)
        url = reverse('clubs:meeting-create', args=[self.club.pk])
        response = self.client.post(url, self.post_data())
        meeting = Meeting.objects.get(title='Book talk')
        self.assertRedirects(response, meeting.get_absolute_url())
        self.assertEqual(meeting.club, self.club)
        self.assertEqual(meeting.created_by, self.owner)

    def test_regular_member_cannot_schedule(self):
        self.client.force_login(self.member)
        url = reverse('clubs:meeting-create', args=[self.club.pk])
        self.assertEqual(self.client.get(url).status_code, 403)

    def test_invalid_meeting_is_not_saved(self):
        self.client.force_login(self.owner)
        url = reverse('clubs:meeting-create', args=[self.club.pk])
        response = self.client.post(url, self.post_data(location=''))
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Meeting.objects.exists())

    def test_meeting_list_defaults_to_upcoming_and_can_show_past(self):
        make_meeting(self.club, 'Coming')
        make_meeting(self.club, 'Gone', timezone.now() - timedelta(days=3))
        url = reverse('clubs:meeting-list', args=[self.club.pk])
        upcoming = self.client.get(url)
        self.assertContains(upcoming, 'Coming')
        self.assertNotContains(upcoming, 'Gone')
        past = self.client.get(url, {'when': 'past'})
        self.assertContains(past, 'Gone')

    def test_meeting_detail_of_private_club_is_protected(self):
        private = make_club(self.owner, 'Hidden', is_private=True)
        meeting = make_meeting(private)
        self.assertEqual(self.client.get(meeting.get_absolute_url()).status_code, 302)
        self.client.force_login(make_user('outsider'))
        self.assertEqual(self.client.get(meeting.get_absolute_url()).status_code, 403)
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get(meeting.get_absolute_url()).status_code, 200)

    def test_owner_updates_and_deletes_meeting(self):
        meeting = make_meeting(self.club)
        self.client.force_login(self.owner)
        response = self.client.post(
            reverse('clubs:meeting-update', args=[meeting.pk]),
            self.post_data(title='Renamed', starts_at=local_input(meeting.starts_at)),
        )
        self.assertRedirects(response, meeting.get_absolute_url())
        meeting.refresh_from_db()
        self.assertEqual(meeting.title, 'Renamed')
        response = self.client.post(reverse('clubs:meeting-delete', args=[meeting.pk]))
        self.assertRedirects(response, reverse('clubs:meeting-list', args=[self.club.pk]))
        self.assertFalse(Meeting.objects.exists())

    def test_member_cannot_edit_or_delete_meeting(self):
        meeting = make_meeting(self.club)
        self.client.force_login(self.member)
        self.assertEqual(self.client.get(reverse('clubs:meeting-update', args=[meeting.pk])).status_code, 403)
        self.assertEqual(self.client.post(reverse('clubs:meeting-delete', args=[meeting.pk])).status_code, 403)


class PollViewTests(TestCase):
    def setUp(self):
        self.owner = make_user('owner')
        self.member = make_user('member')
        self.outsider = make_user('outsider')
        self.books = [make_book('One'), make_book('Two')]
        self.club = make_club(self.owner, books=self.books)
        Membership.objects.create(club=self.club, user=self.member)
        self.poll = make_poll(self.club, self.books)
        self.first, self.second = self.poll.poll_options.all()

    def vote_url(self):
        return reverse('clubs:poll-vote', args=[self.poll.pk])

    def test_owner_creates_poll(self):
        self.client.force_login(self.owner)
        response = self.client.post(reverse('clubs:poll-create', args=[self.club.pk]), {
            'question': 'Pick one',
            'closes_at': local_input(future()),
            'options': [book.pk for book in self.books],
        })
        poll = BookPoll.objects.get(question='Pick one')
        self.assertRedirects(response, poll.get_absolute_url())
        self.assertEqual(poll.poll_options.count(), 2)

    def test_member_cannot_create_poll(self):
        self.client.force_login(self.member)
        self.assertEqual(self.client.get(reverse('clubs:poll-create', args=[self.club.pk])).status_code, 403)

    def test_member_votes_and_can_change_vote(self):
        self.client.force_login(self.member)
        response = self.client.post(self.vote_url(), {'option': self.first.pk})
        self.assertRedirects(response, self.poll.get_absolute_url())
        self.client.post(self.vote_url(), {'option': self.second.pk})
        self.assertEqual(Vote.objects.filter(poll=self.poll, user=self.member).count(), 1)
        self.assertEqual(Vote.objects.get(poll=self.poll, user=self.member).option, self.second)

    def test_invalid_vote_shows_error_and_saves_nothing(self):
        self.client.force_login(self.member)
        response = self.client.post(self.vote_url(), {'option': 99999})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Select one of the books in this poll.')
        self.assertFalse(Vote.objects.exists())

    def test_outsider_cannot_vote(self):
        self.client.force_login(self.outsider)
        self.assertEqual(self.client.post(self.vote_url(), {'option': self.first.pk}).status_code, 403)
        self.assertFalse(Vote.objects.exists())

    def test_cannot_vote_after_poll_closed(self):
        self.poll.close()
        self.client.force_login(self.member)
        self.client.post(self.vote_url(), {'option': self.first.pk})
        self.assertFalse(Vote.objects.exists())

    def test_results_hidden_until_voted(self):
        self.client.force_login(self.member)
        before = self.client.get(self.poll.get_absolute_url())
        self.assertFalse(before.context['show_results'])
        self.assertTrue(before.context['can_vote'])
        self.client.post(self.vote_url(), {'option': self.first.pk})
        after = self.client.get(self.poll.get_absolute_url())
        self.assertTrue(after.context['show_results'])
        self.assertEqual(after.context['total_votes'], 1)

    def test_owner_closes_poll_and_winner_is_shown(self):
        Vote.objects.create(option=self.second, user=self.member)
        self.client.force_login(self.owner)
        self.client.post(reverse('clubs:poll-close', args=[self.poll.pk]))
        self.poll.refresh_from_db()
        self.assertTrue(self.poll.is_closed)
        page = self.client.get(self.poll.get_absolute_url())
        self.assertContains(page, 'Winner:')
        self.assertEqual(page.context['winner'], self.second)

    def test_member_cannot_close_or_delete_poll(self):
        self.client.force_login(self.member)
        self.assertEqual(self.client.post(reverse('clubs:poll-close', args=[self.poll.pk])).status_code, 403)
        self.assertEqual(self.client.post(reverse('clubs:poll-delete', args=[self.poll.pk])).status_code, 403)

    def test_owner_deletes_poll_after_confirmation(self):
        self.client.force_login(self.owner)
        page = self.client.get(reverse('clubs:poll-delete', args=[self.poll.pk]))
        self.assertContains(page, 'Delete this poll?')
        response = self.client.post(reverse('clubs:poll-delete', args=[self.poll.pk]))
        self.assertRedirects(response, self.club.get_absolute_url())
        self.assertFalse(BookPoll.objects.exists())

    def test_poll_of_private_club_is_protected(self):
        private = make_club(self.owner, 'Hidden', is_private=True, books=self.books)
        poll = make_poll(private, self.books, question='Secret poll')
        self.client.force_login(self.outsider)
        self.assertEqual(self.client.get(poll.get_absolute_url()).status_code, 403)


class TemplateTagTests(TestCase):
    def test_percent_of_filter(self):
        self.assertEqual(percent_of(1, 4), 25)
        self.assertEqual(percent_of(2, 3), 67)
        self.assertEqual(percent_of(1, 0), 0)
        self.assertEqual(percent_of('x', 4), 0)

    def test_latest_clubs_tag_skips_private_clubs(self):
        owner = make_user('owner')
        make_club(owner, 'Visible Club')
        make_club(owner, 'Hidden Club', is_private=True)
        html = Template('{% load club_tags %}{% latest_clubs 5 %}').render(Context({}))
        self.assertIn('Visible Club', html)
        self.assertNotIn('Hidden Club', html)


class ReviewFollowUpTests(TestCase):
    def setUp(self):
        self.owner = make_user('owner')
        self.member = make_user('member')
        self.books = [make_book('One'), make_book('Two')]
        self.club = make_club(self.owner, books=self.books)
        self.membership = Membership.objects.create(club=self.club, user=self.member)
        self.poll = make_poll(self.club, self.books)
        self.first, self.second = self.poll.poll_options.all()

    def test_removed_member_vote_is_deleted(self):
        Vote.objects.create(option=self.first, user=self.member)
        self.client.force_login(self.owner)
        self.client.post(reverse('clubs:membership-remove', args=[self.membership.pk]))
        self.assertFalse(Vote.objects.exists())
        self.assertEqual(self.poll.total_votes, 0)

    def test_vote_is_deleted_when_member_leaves(self):
        Vote.objects.create(option=self.first, user=self.member)
        Vote.objects.create(option=self.second, user=self.owner)
        self.client.force_login(self.member)
        self.client.post(reverse('clubs:club-leave', args=[self.club.pk]))
        self.assertEqual(list(Vote.objects.values_list('user__username', flat=True)), ['owner'])

    def test_votes_in_other_clubs_survive_removal(self):
        other = make_club(self.owner, 'Other Club', books=self.books)
        Membership.objects.create(club=other, user=self.member)
        other_poll = make_poll(other, self.books, question='Elsewhere')
        Vote.objects.create(option=other_poll.poll_options.first(), user=self.member)
        self.client.force_login(self.owner)
        self.client.post(reverse('clubs:membership-remove', args=[self.membership.pk]))
        self.assertEqual(Vote.objects.filter(poll=other_poll).count(), 1)

    def test_pending_member_cannot_vote(self):
        pending = make_user('pending')
        Membership.objects.create(club=self.club, user=pending, status=Membership.Status.PENDING)
        self.client.force_login(pending)
        response = self.client.post(reverse('clubs:poll-vote', args=[self.poll.pk]), {'option': self.first.pk})
        self.assertEqual(response.status_code, 403)
        self.assertFalse(Vote.objects.exists())

    def test_vote_for_option_of_another_poll_is_rejected(self):
        other_poll = make_poll(self.club, self.books, question='Another')
        foreign = other_poll.poll_options.first()
        self.client.force_login(self.member)
        response = self.client.post(reverse('clubs:poll-vote', args=[self.poll.pk]), {'option': foreign.pk})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Vote.objects.exists())

    def test_moderator_can_approve_and_remove_memberships(self):
        moderator = make_user('moderator', MODERATORS)
        pending = make_user('pending')
        membership = Membership.objects.create(club=self.club, user=pending, status=Membership.Status.PENDING)
        self.client.force_login(moderator)
        self.client.post(reverse('clubs:membership-approve', args=[membership.pk]))
        membership.refresh_from_db()
        self.assertTrue(membership.is_active)
        self.client.post(reverse('clubs:membership-remove', args=[membership.pk]))
        self.assertIsNone(self.club.get_membership(pending))

    def test_switching_to_public_activates_pending_requests(self):
        self.club.is_private = True
        self.club.save()
        pending = make_user('pending')
        Membership.objects.create(club=self.club, user=pending, status=Membership.Status.PENDING)
        self.client.force_login(self.owner)
        self.client.post(reverse('clubs:club-update', args=[self.club.pk]), {'name': self.club.name})
        self.club.refresh_from_db()
        self.assertFalse(self.club.is_private)
        self.assertTrue(self.club.is_active_member(pending))

    def test_staying_private_keeps_requests_pending(self):
        self.club.is_private = True
        self.club.save()
        pending = make_user('pending')
        Membership.objects.create(club=self.club, user=pending, status=Membership.Status.PENDING)
        self.client.force_login(self.owner)
        self.client.post(reverse('clubs:club-update', args=[self.club.pk]), {'name': 'Renamed', 'is_private': 'on'})
        self.assertFalse(self.club.is_active_member(pending))

    def count_home_queries(self):
        with CaptureQueriesContext(connection) as context:
            self.client.get(reverse('core:home'))
        return len(context)

    def test_home_page_queries_do_not_grow_with_the_number_of_clubs(self):
        before = self.count_home_queries()
        for index in range(4):
            make_club(make_user(f'user{index}'), f'Club {index}')
        self.assertEqual(self.count_home_queries(), before)
