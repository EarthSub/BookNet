import re

from django.core import mail
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import AppUser
from core.security import ActionRateLimiter

OLD_PASSWORD = 'Old-Passw0rd-Secret'
NEW_PASSWORD = 'Brand-New-Passw0rd!'


class PasswordResetTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = AppUser.objects.create_user(username='reader', email='reader@example.com', password=OLD_PASSWORD)
        self.url = reverse('accounts:password-reset')

    def tearDown(self):
        cache.clear()

    def request_reset(self, email='reader@example.com'):
        return self.client.post(self.url, {'email': email})

    def reset_link(self):
        match = re.search(r'https?://\S+/reset/\S+/\S+/', mail.outbox[-1].body)
        self.assertIsNotNone(match, mail.outbox[-1].body)
        return match.group(0)

    def test_login_page_links_to_the_reset_form(self):
        self.assertContains(self.client.get(reverse('accounts:login')), self.url)

    def test_form_is_public_and_styled(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'placeholder="name@example.com"')
        self.assertContains(response, 'Forgot your password?')

    def test_existing_address_receives_a_link(self):
        response = self.request_reset()
        self.assertRedirects(response, reverse('accounts:password-reset-done'))
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ['reader@example.com'])
        self.assertEqual(mail.outbox[0].subject, 'BookNet password reset')
        self.assertIn('reader', mail.outbox[0].body)

    @override_settings(SITE_URL='https://booknet.example')
    def test_link_uses_the_configured_site_address(self):
        self.request_reset()
        self.assertTrue(self.reset_link().startswith('https://booknet.example/accounts/reset/'))

    def test_unknown_address_gets_the_same_answer_and_no_email(self):
        known = self.request_reset()
        unknown = self.request_reset('nobody@example.com')
        self.assertEqual(known.status_code, unknown.status_code)
        self.assertEqual(known.url, unknown.url)
        self.assertEqual(len(mail.outbox), 1)

    def test_inactive_accounts_get_no_email(self):
        self.user.is_active = False
        self.user.save()
        self.request_reset()
        self.assertEqual(len(mail.outbox), 0)

    def test_invalid_email_is_reported(self):
        response = self.client.post(self.url, {'email': 'not-an-email'})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Enter a valid email address')

    def test_empty_email_is_reported(self):
        self.assertContains(self.client.post(self.url, {}), 'Please enter your email address.')

    def test_done_page_does_not_reveal_whether_the_account_exists(self):
        response = self.client.get(reverse('accounts:password-reset-done'))
        self.assertContains(response, 'If an account with that address exists')

    def test_full_flow_changes_the_password(self):
        self.request_reset()
        response = self.client.get(self.reset_link(), follow=True)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Choose a new password')
        set_url = response.redirect_chain[-1][0]
        response = self.client.post(set_url, {'new_password1': NEW_PASSWORD, 'new_password2': NEW_PASSWORD})
        self.assertRedirects(response, reverse('accounts:password-reset-complete'))
        self.assertTrue(self.client.login(username='reader', password=NEW_PASSWORD))
        self.client.logout()
        self.assertFalse(self.client.login(username='reader', password=OLD_PASSWORD))

    def test_link_can_only_be_used_once(self):
        self.request_reset()
        link = self.reset_link()
        response = self.client.get(link, follow=True)
        set_url = response.redirect_chain[-1][0]
        self.client.post(set_url, {'new_password1': NEW_PASSWORD, 'new_password2': NEW_PASSWORD})
        again = self.client.get(link, follow=True)
        self.assertContains(again, 'This link is not valid')

    def test_tampered_link_is_rejected(self):
        self.request_reset()
        link = self.reset_link()[:-2] + 'x/'
        self.assertContains(self.client.get(link, follow=True), 'This link is not valid')

    def test_weak_or_mismatched_passwords_are_rejected(self):
        self.request_reset()
        response = self.client.get(self.reset_link(), follow=True)
        set_url = response.redirect_chain[-1][0]
        weak = self.client.post(set_url, {'new_password1': '12345678', 'new_password2': '12345678'})
        self.assertEqual(weak.status_code, 200)
        self.assertTrue(weak.context['form'].errors)
        mismatch = self.client.post(set_url, {'new_password1': NEW_PASSWORD, 'new_password2': NEW_PASSWORD + 'x'})
        self.assertContains(mismatch, 'The two password fields')
        self.assertTrue(self.client.login(username='reader', password=OLD_PASSWORD))

    def test_complete_page_links_to_login(self):
        self.assertContains(self.client.get(reverse('accounts:password-reset-complete')), reverse('accounts:login'))

    def test_expired_link_is_rejected(self):
        self.request_reset()
        link = self.reset_link()
        with override_settings(PASSWORD_RESET_TIMEOUT=-1):
            self.assertContains(self.client.get(link, follow=True), 'This link is not valid')

    def test_requests_are_rate_limited(self):
        for _ in range(5):
            self.assertEqual(self.request_reset().status_code, 302)
        response = self.request_reset()
        self.assertEqual(response.status_code, 429)
        self.assertContains(response, 'Too many reset requests', status_code=429)
        self.assertEqual(len(mail.outbox), 5)

    def test_mail_failure_does_not_break_the_page(self):
        from unittest import mock
        with mock.patch('django.core.mail.message.EmailMultiAlternatives.send', side_effect=OSError('smtp down')):
            with self.assertLogs('django.contrib.auth', level='ERROR'):
                response = self.request_reset()
        self.assertRedirects(response, reverse('accounts:password-reset-done'))


class ActionRateLimiterTests(TestCase):
    def setUp(self):
        cache.clear()

    def tearDown(self):
        cache.clear()

    def test_blocks_after_the_limit_and_is_scoped(self):
        from django.test import RequestFactory
        request = RequestFactory().post('/', REMOTE_ADDR='4.4.4.4')
        limiter = ActionRateLimiter(request, 'demo', 2)
        self.assertFalse(limiter.is_blocked())
        limiter.hit()
        limiter.hit()
        self.assertTrue(limiter.is_blocked())
        self.assertFalse(ActionRateLimiter(request, 'other', 2).is_blocked())
        other = RequestFactory().post('/', REMOTE_ADDR='5.5.5.5')
        self.assertFalse(ActionRateLimiter(other, 'demo', 2).is_blocked())
