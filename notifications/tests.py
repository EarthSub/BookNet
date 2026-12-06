from datetime import timedelta
from unittest import mock

from django.contrib.auth.models import Group
from django.core import mail
from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.groups import MEMBERS
from accounts.models import AppUser
from booknet import celery_app
from catalog.models import Author, Book, Genre
from clubs.models import BookPoll, Club, Meeting, Membership
from contact.models import ContactMessage
from notifications.channels import CHANNELS, EmailChannel, InAppChannel, OutgoingNotification
from notifications.models import Notification, TaskLog
from notifications.services import notify
from notifications.tasks import (
    deliver_digest,
    notify_poll_created,
    purge_old_task_logs,
    send_contact_email,
    send_meeting_reminders,
    send_weekly_digest,
    send_welcome_email,
)
from reviews.models import Review

PASSWORD = 'Str0ng-Passw0rd!'
Kind = Notification.Kind


def make_user(username='reader', email=True):
    user = AppUser.objects.create_user(
        username=username, email=f'{username}@example.com' if email else '', password=PASSWORD,
    )
    user.groups.add(Group.objects.get(name=MEMBERS))
    return user


def make_book(title='The Hobbit'):
    book = Book.objects.create(title=title)
    book.authors.add(Author.objects.get_or_create(name='J. R. R. Tolkien')[0])
    book.genres.add(Genre.objects.get_or_create(name='Fantasy')[0])
    return book


def make_club(owner, name='Night Owls'):
    return Club.objects.create(name=name, owner=owner)


def make_meeting(club, hours_from_now, title='Monthly meetup'):
    return Meeting.objects.create(
        club=club,
        title=title,
        starts_at=timezone.now() + timedelta(hours=hours_from_now),
        location='Central Library',
    )


class NotificationModelTests(TestCase):
    def setUp(self):
        self.user = make_user()

    def make(self, **extra):
        data = {'user': self.user, 'kind': Kind.WELCOME, 'title': 'Hello', 'message': 'Welcome aboard'}
        data.update(extra)
        return Notification.objects.create(**data)

    def test_str_and_defaults(self):
        notification = self.make()
        self.assertEqual(str(notification), 'Hello -> reader')
        self.assertFalse(notification.is_read)

    def test_dedupe_key_is_unique_per_user(self):
        self.make(dedupe_key='welcome')
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.make(dedupe_key='welcome')
        self.make(dedupe_key='welcome', user=make_user('other'))

    def test_empty_dedupe_keys_do_not_conflict(self):
        self.make()
        self.make()
        self.assertEqual(Notification.objects.count(), 2)

    def test_unread_queryset_and_mark_all_read(self):
        self.make()
        self.make(is_read=True)
        other = self.make(user=make_user('other'))
        self.assertEqual(Notification.objects.for_user(self.user).unread().count(), 1)
        self.assertEqual(Notification.objects.for_user(self.user).mark_all_read(), 1)
        self.assertEqual(Notification.objects.for_user(self.user).unread().count(), 0)
        other.refresh_from_db()
        self.assertFalse(other.is_read)

    def test_newest_first(self):
        first = self.make(title='First')
        second = self.make(title='Second')
        self.assertEqual(list(Notification.objects.all()), [second, first])


class TaskLogModelTests(TestCase):
    def test_str_and_duration(self):
        log = TaskLog.objects.create(task_id='abc', name='notifications.demo')
        self.assertEqual(str(log), 'notifications.demo [Started]')
        self.assertIsNone(log.duration)
        log.finished_at = log.started_at + timedelta(seconds=3)
        self.assertEqual(log.duration, timedelta(seconds=3))

    def test_task_id_is_unique(self):
        TaskLog.objects.create(task_id='abc', name='a')
        with self.assertRaises(IntegrityError), transaction.atomic():
            TaskLog.objects.create(task_id='abc', name='b')


class ChannelAndServiceTests(TestCase):
    def setUp(self):
        self.user = make_user()

    def outgoing(self, **extra):
        data = {'user': self.user, 'kind': Kind.WELCOME, 'title': 'Hi', 'body': 'Body text', 'url': '/catalog/'}
        data.update(extra)
        return OutgoingNotification(**data)

    def test_registry_contains_both_channels(self):
        self.assertIsInstance(CHANNELS['in_app'], InAppChannel)
        self.assertIsInstance(CHANNELS['email'], EmailChannel)

    def test_in_app_channel_creates_a_record(self):
        self.assertTrue(InAppChannel().deliver(self.outgoing()))
        notification = Notification.objects.get()
        self.assertEqual((notification.user, notification.url), (self.user, '/catalog/'))

    def test_in_app_channel_respects_dedupe_key(self):
        channel = InAppChannel()
        self.assertTrue(channel.deliver(self.outgoing(dedupe_key='k')))
        self.assertFalse(channel.deliver(self.outgoing(dedupe_key='k')))
        self.assertEqual(Notification.objects.count(), 1)

    @override_settings(SITE_URL='https://booknet.example')
    def test_email_channel_sends_a_message_with_a_link(self):
        self.assertTrue(EmailChannel().deliver(self.outgoing()))
        message = mail.outbox[0]
        self.assertEqual(message.to, ['reader@example.com'])
        self.assertEqual(message.subject, '[BookNet] Hi')
        self.assertIn('https://booknet.example/catalog/', message.body)

    def test_email_channel_skips_users_without_address(self):
        user = make_user('silent', email=False)
        self.assertFalse(EmailChannel().deliver(self.outgoing(user=user)))
        self.assertEqual(len(mail.outbox), 0)

    def test_notify_uses_the_channels_of_the_kind(self):
        self.assertEqual(notify(self.user, Kind.WELCOME, 'Hi', 'Body'), ['in_app', 'email'])
        self.assertEqual(notify(self.user, Kind.POLL_CREATED, 'Poll', 'Body'), ['in_app'])
        self.assertEqual(len(mail.outbox), 1)

    def test_duplicate_does_not_send_a_second_email(self):
        notify(self.user, Kind.WELCOME, 'Hi', 'Body', dedupe_key='welcome')
        self.assertEqual(notify(self.user, Kind.WELCOME, 'Hi', 'Body', dedupe_key='welcome'), [])
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(Notification.objects.count(), 1)


class CeleryConfigurationTests(TestCase):
    def test_tasks_run_eagerly_without_a_broker(self):
        from django.conf import settings
        self.assertFalse(settings.CELERY_BROKER_URL)
        self.assertTrue(settings.CELERY_TASK_ALWAYS_EAGER)

    def test_every_scheduled_task_is_registered(self):
        from django.conf import settings
        celery_app.loader.import_default_modules()
        for entry in settings.CELERY_BEAT_SCHEDULE.values():
            self.assertIn(entry['task'], celery_app.tasks, entry['task'])

    def test_tasks_retry_with_backoff(self):
        task = send_welcome_email
        self.assertEqual(task.max_retries, 3)
        self.assertTrue(task.retry_backoff)
        self.assertIn(Exception, task.autoretry_for)


class TaskTests(TestCase):
    def setUp(self):
        self.user = make_user()

    def test_welcome_email_is_sent_and_logged(self):
        result = send_welcome_email.delay(self.user.pk)
        self.assertTrue(result.successful())
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(Notification.objects.get().kind, Kind.WELCOME)
        log = TaskLog.objects.get()
        self.assertEqual((log.name, log.status), ('notifications.send_welcome_email', TaskLog.Status.SUCCESS))
        self.assertIsNotNone(log.finished_at)
        self.assertIn(str(self.user.pk), log.arguments)

    def test_welcome_email_is_idempotent(self):
        send_welcome_email.delay(self.user.pk)
        result = send_welcome_email.delay(self.user.pk)
        self.assertEqual(result.result, 'welcome already sent')
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(Notification.objects.count(), 1)

    def test_failing_task_is_logged_as_failure(self):
        result = send_welcome_email.delay(999999)
        self.assertTrue(result.failed())
        log = TaskLog.objects.get()
        self.assertEqual(log.status, TaskLog.Status.FAILURE)
        self.assertIn('does not exist', log.error)

    def test_transient_error_is_retried(self):
        original = EmailChannel.deliver
        calls = {'count': 0}

        def flaky(channel, notification):
            calls['count'] += 1
            if calls['count'] == 1:
                raise OSError('temporary failure')
            return original(channel, notification)

        with mock.patch.object(EmailChannel, 'deliver', flaky):
            result = send_welcome_email.delay(self.user.pk)
        self.assertTrue(result.successful())
        self.assertEqual(calls['count'], 2)
        self.assertEqual(TaskLog.objects.filter(status=TaskLog.Status.SUCCESS).count(), 1)
        self.assertEqual(TaskLog.objects.get().retries, 1)
        self.assertEqual(Notification.objects.count(), 1)
        self.assertEqual(len(mail.outbox), 1)

    def test_contact_email_task(self):
        message = ContactMessage.objects.create(
            name='Ann', email='ann@example.com', subject='Hello', message='A long enough message.',
        )
        with override_settings(CONTACT_RECIPIENT='team@example.com'):
            send_contact_email.delay(message.pk)
        self.assertEqual(mail.outbox[0].to, ['team@example.com'])
        self.assertEqual(mail.outbox[0].reply_to, ['ann@example.com'])

    def test_purge_old_task_logs(self):
        old = TaskLog.objects.create(task_id='old', name='x')
        TaskLog.objects.filter(pk=old.pk).update(started_at=timezone.now() - timedelta(days=45))
        TaskLog.objects.create(task_id='new', name='x')
        purge_old_task_logs.delay()
        self.assertEqual(set(TaskLog.objects.values_list('task_id', flat=True)) - {
            log.task_id for log in TaskLog.objects.filter(name='notifications.purge_old_task_logs')
        }, {'new'})


class MeetingReminderTests(TestCase):
    def setUp(self):
        self.owner = make_user('owner')
        self.member = make_user('member')
        self.pending = make_user('pending')
        self.club = make_club(self.owner)
        Membership.objects.create(club=self.club, user=self.member)
        Membership.objects.create(club=self.club, user=self.pending, status=Membership.Status.PENDING)

    def reminders(self):
        return Notification.objects.filter(kind=Kind.MEETING_REMINDER)

    def test_upcoming_meeting_reminds_active_members_only(self):
        meeting = make_meeting(self.club, 5)
        result = send_meeting_reminders.delay()
        self.assertEqual(result.result, '2 reminders sent')
        self.assertEqual({n.user.username for n in self.reminders()}, {'owner', 'member'})
        self.assertEqual(len(mail.outbox), 2)
        notification = self.reminders().first()
        self.assertEqual(notification.url, meeting.get_absolute_url())
        self.assertIn('Central Library', notification.message)

    def test_far_future_and_past_meetings_are_ignored(self):
        make_meeting(self.club, 72, 'Later')
        make_meeting(self.club, -3, 'Earlier')
        send_meeting_reminders.delay()
        self.assertEqual(self.reminders().count(), 0)

    def test_running_twice_does_not_duplicate_reminders(self):
        make_meeting(self.club, 5)
        send_meeting_reminders.delay()
        result = send_meeting_reminders.delay()
        self.assertEqual(result.result, '0 reminders sent')
        self.assertEqual(self.reminders().count(), 2)
        self.assertEqual(len(mail.outbox), 2)

    def test_each_meeting_gets_its_own_reminder(self):
        make_meeting(self.club, 5, 'First')
        make_meeting(self.club, 10, 'Second')
        send_meeting_reminders.delay()
        self.assertEqual(self.reminders().count(), 4)

    def test_custom_window(self):
        make_meeting(self.club, 30)
        send_meeting_reminders.delay(hours_ahead=48)
        self.assertEqual(self.reminders().count(), 2)


class WeeklyDigestTests(TestCase):
    def setUp(self):
        self.ann = make_user('ann')
        self.bob = make_user('bob')
        self.silent = make_user('silent', email=False)

    def rate(self, book, rating):
        Review.objects.create(book=book, author=make_user(f'critic{book.pk}{rating}'), rating=rating, text='A long enough review.')

    def digests(self):
        return Notification.objects.filter(kind=Kind.DIGEST)

    def test_digest_is_skipped_without_rated_books(self):
        result = send_weekly_digest.delay()
        self.assertEqual(result.result, 'no rated books yet, digest skipped')
        self.assertEqual(self.digests().count(), 0)

    def test_digest_reaches_every_active_user_and_emails_those_with_an_address(self):
        self.rate(make_book('Dune'), 5)
        mail.outbox.clear()
        Notification.objects.all().delete()
        result = send_weekly_digest.delay()
        self.assertIn('queued', result.result)
        recipients = {message.to[0] for message in mail.outbox}
        self.assertIn('ann@example.com', recipients)
        self.assertIn('bob@example.com', recipients)
        self.assertNotIn('', recipients)
        self.assertEqual(len(mail.outbox), 3)
        self.assertEqual(self.digests().filter(user=self.silent).count(), 1)

    def test_digest_lists_the_best_books_first(self):
        self.rate(make_book('Average'), 3)
        self.rate(make_book('Great'), 5)
        send_weekly_digest.delay()
        body = self.digests().filter(user=self.ann).get().message
        self.assertLess(body.index('Great'), body.index('Average'))

    def test_digest_is_sent_once_per_week(self):
        self.rate(make_book('Dune'), 5)
        send_weekly_digest.delay()
        count = self.digests().count()
        sent = len(mail.outbox)
        send_weekly_digest.delay()
        self.assertEqual(self.digests().count(), count)
        self.assertEqual(len(mail.outbox), sent)

    def test_digest_only_lists_the_top_five(self):
        for index in range(7):
            self.rate(make_book(f'Book {index}'), 5 - index % 3)
        send_weekly_digest.delay()
        body = self.digests().filter(user=self.ann).get().message
        self.assertEqual(body.count('/5 ('), 5)

    def test_deliver_digest_ignores_deleted_books(self):
        book = make_book('Gone')
        deliver_digest.delay(self.ann.pk, '2026-w01', [book.pk, 99999])
        self.assertIn('Gone', self.digests().get().message)
        self.assertNotIn('99999', self.digests().get().message)


class PollNotificationTests(TestCase):
    def setUp(self):
        self.owner = make_user('owner')
        self.member = make_user('member')
        self.club = make_club(self.owner)
        Membership.objects.create(club=self.club, user=self.member)

    def make_poll(self):
        return BookPoll.objects.create(
            club=self.club,
            question='What do we read next?',
            closes_at=timezone.now() + timedelta(days=3),
            created_by=self.owner,
        )

    def test_members_except_the_creator_are_notified(self):
        poll = self.make_poll()
        result = notify_poll_created.delay(poll.pk)
        self.assertEqual(result.result, '1 members notified')
        notification = Notification.objects.get()
        self.assertEqual((notification.user, notification.kind), (self.member, Kind.POLL_CREATED))
        self.assertEqual(notification.url, poll.get_absolute_url())
        self.assertEqual(len(mail.outbox), 0)

    def test_notifying_twice_is_harmless(self):
        poll = self.make_poll()
        notify_poll_created.delay(poll.pk)
        notify_poll_created.delay(poll.pk)
        self.assertEqual(Notification.objects.count(), 1)

    def test_creating_a_poll_through_the_view_queues_the_task(self):
        book_a, book_b = make_book('Dune'), make_book('Emma')
        self.club.books.add(book_a, book_b)
        self.client.login(username='owner', password=PASSWORD)
        url = reverse('clubs:poll-create', kwargs={'club_pk': self.club.pk})
        data = {
            'question': 'What do we read next?',
            'closes_at': (timezone.now() + timedelta(days=3)).strftime('%Y-%m-%dT%H:%M'),
            'options': [book_a.pk, book_b.pk],
        }
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(url, data)
        self.assertEqual(response.status_code, 302, getattr(response, 'context', None) and response.context['form'].errors)
        self.assertEqual(Notification.objects.filter(user=self.member, kind=Kind.POLL_CREATED).count(), 1)


class RegistrationWelcomeTests(TestCase):
    def test_registering_queues_the_welcome_email(self):
        data = {
            'username': 'newbie',
            'email': 'newbie@example.com',
            'password1': PASSWORD,
            'password2': PASSWORD,
        }
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(reverse('accounts:register'), data)
        self.assertEqual(response.status_code, 302, getattr(response, 'context', None) and response.context['form'].errors)
        self.assertEqual(Notification.objects.filter(user__username='newbie', kind=Kind.WELCOME).count(), 1)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ['newbie@example.com'])


class NotificationViewTests(TestCase):
    def setUp(self):
        self.user = make_user()
        self.other = make_user('other')
        self.first = Notification.objects.create(
            user=self.user, kind=Kind.POLL_CREATED, title='Poll', message='Vote now', url='/clubs/',
        )
        self.second = Notification.objects.create(user=self.user, kind=Kind.WELCOME, title='Welcome', message='Hello')
        self.foreign = Notification.objects.create(user=self.other, kind=Kind.WELCOME, title='Secret', message='x')
        self.list_url = reverse('notifications:notification-list')

    def login(self, username='reader'):
        self.client.login(username=username, password=PASSWORD)

    def test_list_requires_login(self):
        self.assertRedirects(self.client.get(self.list_url), f"{reverse('accounts:login')}?next={self.list_url}")

    def test_user_sees_only_own_notifications(self):
        self.login()
        response = self.client.get(self.list_url)
        self.assertEqual(set(response.context['notifications']), {self.first, self.second})
        self.assertNotContains(response, 'Secret')
        self.assertEqual(response.context['unread_total'], 2)

    def test_unread_filter(self):
        self.first.is_read = True
        self.first.save()
        self.login()
        response = self.client.get(self.list_url, {'unread': '1'})
        self.assertEqual(list(response.context['notifications']), [self.second])
        self.assertTrue(response.context['only_unread'])

    def test_empty_state(self):
        make_user('quiet')
        self.login('quiet')
        self.assertContains(self.client.get(self.list_url), 'no notifications yet')

    def test_pagination(self):
        for index in range(20):
            Notification.objects.create(user=self.user, kind=Kind.DIGEST, title=f'N{index}', message='m')
        self.login()
        response = self.client.get(self.list_url)
        self.assertEqual(len(response.context['notifications']), 15)
        self.assertTrue(response.context['is_paginated'])

    def test_marking_one_as_read_redirects_to_its_target(self):
        self.login()
        response = self.client.post(reverse('notifications:notification-read', kwargs={'pk': self.first.pk}))
        self.assertRedirects(response, '/clubs/', fetch_redirect_response=False)
        self.first.refresh_from_db()
        self.assertTrue(self.first.is_read)

    def test_notification_without_target_returns_to_the_list(self):
        self.login()
        response = self.client.post(reverse('notifications:notification-read', kwargs={'pk': self.second.pk}))
        self.assertRedirects(response, self.list_url)

    def test_external_targets_are_not_followed(self):
        self.first.url = 'https://evil.example.com/'
        self.first.save()
        self.login()
        response = self.client.post(reverse('notifications:notification-read', kwargs={'pk': self.first.pk}))
        self.assertRedirects(response, self.list_url)

    def test_other_users_notifications_are_not_reachable(self):
        self.login()
        response = self.client.post(reverse('notifications:notification-read', kwargs={'pk': self.foreign.pk}))
        self.assertEqual(response.status_code, 404)
        self.foreign.refresh_from_db()
        self.assertFalse(self.foreign.is_read)

    def test_read_endpoints_accept_post_only(self):
        self.login()
        self.assertEqual(self.client.get(reverse('notifications:notification-read', kwargs={'pk': self.first.pk})).status_code, 405)
        self.assertEqual(self.client.get(reverse('notifications:mark-all-read')).status_code, 405)

    def test_anonymous_cannot_mark_as_read(self):
        response = self.client.post(reverse('notifications:notification-read', kwargs={'pk': self.first.pk}))
        self.assertEqual(response.status_code, 302)
        self.first.refresh_from_db()
        self.assertFalse(self.first.is_read)

    def test_mark_all_read_only_touches_own_notifications(self):
        self.login()
        response = self.client.post(reverse('notifications:mark-all-read'), follow=True)
        self.assertContains(response, 'All notifications are marked as read.')
        self.assertEqual(Notification.objects.for_user(self.user).unread().count(), 0)
        self.foreign.refresh_from_db()
        self.assertFalse(self.foreign.is_read)

    def test_bell_shows_the_unread_count(self):
        self.login()
        response = self.client.get(reverse('core:home'))
        self.assertContains(response, 'notification-count')
        self.assertContains(response, '2 unread')

    def test_bell_is_hidden_for_anonymous_users(self):
        self.assertNotContains(self.client.get(reverse('core:home')), 'notification-count')

    def test_bell_disappears_when_everything_is_read(self):
        Notification.objects.for_user(self.user).mark_all_read()
        self.login()
        self.assertNotContains(self.client.get(reverse('core:home')), 'notification-count')

    def test_navigation_links_to_notifications(self):
        self.login()
        self.assertContains(self.client.get(reverse('core:home')), self.list_url)


class NotificationAdminTests(TestCase):
    def test_task_logs_cannot_be_added_by_hand(self):
        from django.contrib import admin
        from django.test import RequestFactory

        from notifications.admin import TaskLogAdmin

        model_admin = TaskLogAdmin(TaskLog, admin.site)
        self.assertFalse(model_admin.has_add_permission(RequestFactory().get('/')))
        self.assertIn('status', model_admin.readonly_fields)
