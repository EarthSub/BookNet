from datetime import timedelta
from unittest import mock

from django.contrib.auth.models import Group
from django.core import mail
from django.core.exceptions import ValidationError
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.groups import MEMBERS
from accounts.models import AppUser
from contact.admin import ContactMessageAdmin
from contact.forms import MAX_MESSAGES_PER_HOUR, ContactForm
from contact.models import ContactMessage
from notifications.models import TaskLog

PASSWORD = 'Str0ng-Passw0rd!'
VALID = {
    'name': 'Ann Reader',
    'email': 'ann@example.com',
    'topic': 'question',
    'subject': 'Opening hours',
    'message': 'When does the next club meeting start?',
    'website': '',
}


def make_message(**extra):
    data = {'name': 'Ann', 'email': 'ann@example.com', 'subject': 'Hello', 'message': 'A long enough message.'}
    data.update(extra)
    return ContactMessage.objects.create(**data)


class ContactMessageModelTests(TestCase):
    def test_str_and_defaults(self):
        message = make_message()
        self.assertEqual(str(message), 'Hello (ann@example.com)')
        self.assertEqual(message.topic, ContactMessage.Topic.QUESTION)
        self.assertFalse(message.is_handled)

    def test_short_message_fails_validation(self):
        message = ContactMessage(name='A', email='a@example.com', subject='S', message='short')
        with self.assertRaises(ValidationError) as caught:
            message.full_clean()
        self.assertIn('message', caught.exception.message_dict)

    def test_newest_messages_come_first(self):
        first = make_message(subject='First')
        second = make_message(subject='Second')
        self.assertEqual(list(ContactMessage.objects.all()), [second, first])

    def test_deleting_the_user_keeps_the_message(self):
        user = AppUser.objects.create_user('ann', 'ann@example.com', PASSWORD)
        message = make_message(user=user)
        user.delete()
        message.refresh_from_db()
        self.assertIsNone(message.user)


class ContactFormTests(TestCase):
    def test_valid_form(self):
        form = ContactForm(VALID)
        self.assertTrue(form.is_valid(), form.errors)

    def test_required_fields_have_friendly_errors(self):
        form = ContactForm({})
        self.assertFalse(form.is_valid())
        self.assertEqual(form.errors['name'], ['Please tell us your name.'])
        self.assertEqual(form.errors['email'], ['Please enter your email address.'])
        self.assertEqual(form.errors['message'], ['Please write your message.'])

    def test_invalid_email_is_rejected(self):
        form = ContactForm({**VALID, 'email': 'not-an-email'})
        self.assertFalse(form.is_valid())
        self.assertIn('email', form.errors)

    def test_short_message_is_rejected(self):
        form = ContactForm({**VALID, 'message': '  hi  '})
        self.assertFalse(form.is_valid())
        self.assertIn('too short', form.errors['message'][0])

    def test_values_are_normalised(self):
        form = ContactForm({**VALID, 'name': '  Ann   Reader ', 'email': ' ANN@Example.COM ', 'subject': ' Hi   there '})
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data['name'], 'Ann Reader')
        self.assertEqual(form.cleaned_data['email'], 'ann@example.com')
        self.assertEqual(form.cleaned_data['subject'], 'Hi there')

    def test_honeypot_blocks_bots(self):
        form = ContactForm({**VALID, 'website': 'http://spam.example.com'})
        self.assertFalse(form.is_valid())
        self.assertIn('spam', form.non_field_errors()[0])

    def test_rate_limit_per_email(self):
        for _ in range(MAX_MESSAGES_PER_HOUR):
            make_message()
        form = ContactForm(VALID)
        self.assertFalse(form.is_valid())
        self.assertIn('try again later', form.non_field_errors()[0])

    def test_old_messages_do_not_count_towards_the_limit(self):
        for _ in range(MAX_MESSAGES_PER_HOUR):
            message = make_message()
            ContactMessage.objects.filter(pk=message.pk).update(created_at=timezone.now() - timedelta(hours=2))
        self.assertTrue(ContactForm(VALID).is_valid())

    def test_other_emails_are_not_limited(self):
        for _ in range(MAX_MESSAGES_PER_HOUR):
            make_message(email='other@example.com')
        self.assertTrue(ContactForm(VALID).is_valid())


@override_settings(CONTACT_RECIPIENT='team@example.com')
class ContactViewTests(TestCase):
    def setUp(self):
        self.url = reverse('contact:contact')

    def test_page_is_public(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Send message')

    def test_honeypot_field_is_hidden_from_people(self):
        self.assertContains(self.client.get(self.url), 'visually-hidden')

    def test_logged_in_user_gets_prefilled_form(self):
        user = AppUser.objects.create_user('ann', 'ann@example.com', PASSWORD)
        user.groups.add(Group.objects.get(name=MEMBERS))
        self.client.login(username='ann', password=PASSWORD)
        response = self.client.get(self.url)
        self.assertEqual(response.context['form'].initial['email'], 'ann@example.com')

    def test_anonymous_message_is_stored_and_emailed(self):
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(self.url, VALID, follow=True)
        self.assertRedirects(response, reverse('contact:thanks'))
        message = ContactMessage.objects.get()
        self.assertIsNone(message.user)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ['team@example.com'])
        self.assertIn('Opening hours', mail.outbox[0].subject)
        self.assertIn('ann@example.com', mail.outbox[0].body)
        self.assertEqual(mail.outbox[0].reply_to, ['ann@example.com'])
        self.assertContains(response, 'Thank you')

    def test_logged_in_message_is_linked_to_the_user(self):
        user = AppUser.objects.create_user('ann', 'ann@example.com', PASSWORD)
        self.client.login(username='ann', password=PASSWORD)
        self.client.post(self.url, VALID)
        self.assertEqual(ContactMessage.objects.get().user, user)

    def test_invalid_post_shows_errors_and_sends_nothing(self):
        response = self.client.post(self.url, {**VALID, 'message': ''})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Please write your message.')
        self.assertEqual(ContactMessage.objects.count(), 0)
        self.assertEqual(len(mail.outbox), 0)

    def test_spam_is_not_stored(self):
        self.client.post(self.url, {**VALID, 'website': 'http://spam.example.com'})
        self.assertEqual(ContactMessage.objects.count(), 0)

    def test_message_is_kept_even_if_email_fails(self):
        with mock.patch('notifications.tasks.EmailMessage.send', side_effect=OSError('smtp down')):
            with self.captureOnCommitCallbacks(execute=True):
                response = self.client.post(self.url, VALID)
        self.assertRedirects(response, reverse('contact:thanks'))
        self.assertEqual(ContactMessage.objects.count(), 1)
        log = TaskLog.objects.get(name='notifications.send_contact_email')
        self.assertEqual(log.status, TaskLog.Status.FAILURE)
        self.assertIn('smtp down', log.error)

    def test_thanks_page(self):
        self.assertContains(self.client.get(reverse('contact:thanks')), 'Thank you')

    def test_navigation_links_to_contact(self):
        self.assertContains(self.client.get(reverse('core:home')), self.url)


class ContactAdminTests(TestCase):
    def test_mark_handled_action(self):
        from django.contrib import admin
        from django.contrib.messages.storage.fallback import FallbackStorage
        from django.test import RequestFactory

        first, second = make_message(), make_message(subject='Other')
        request = RequestFactory().get('/')
        request.session = {}
        request._messages = FallbackStorage(request)
        model_admin = ContactMessageAdmin(ContactMessage, admin.site)
        model_admin.mark_handled(request, ContactMessage.objects.all())
        self.assertEqual(ContactMessage.objects.filter(is_handled=True).count(), 2)
