from django.core.cache import cache
from django.test import RequestFactory, SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from accounts.models import AppUser
from catalog.models import Author, Book
from clubs.models import Club
from core import cache as home_cache
from core.security import (
    MAX_FAILURES_PER_ACCOUNT,
    MAX_FAILURES_PER_ADDRESS,
    LoginAttemptLimiter,
    client_ip,
)

PASSWORD = 'Str0ng-Passw0rd!'


class ClientIpTests(SimpleTestCase):
    def request(self, **meta):
        return RequestFactory().get('/', **meta)

    def test_remote_addr_is_used_by_default(self):
        request = self.request(REMOTE_ADDR='10.0.0.5', HTTP_X_FORWARDED_FOR='1.2.3.4')
        self.assertEqual(client_ip(request), '10.0.0.5')

    @override_settings(TRUSTED_PROXY=True)
    def test_forwarded_header_is_used_behind_a_trusted_proxy(self):
        request = self.request(REMOTE_ADDR='10.0.0.5', HTTP_X_FORWARDED_FOR='1.2.3.4, 10.0.0.9')
        self.assertEqual(client_ip(request), '1.2.3.4')

    @override_settings(TRUSTED_PROXY=True)
    def test_missing_forwarded_header_falls_back_to_remote_addr(self):
        self.assertEqual(client_ip(self.request(REMOTE_ADDR='10.0.0.5')), '10.0.0.5')


class LoginAttemptLimiterTests(TestCase):
    def setUp(self):
        cache.clear()
        self.request = RequestFactory().post('/', REMOTE_ADDR='9.9.9.9')

    def tearDown(self):
        cache.clear()

    def test_blocks_after_too_many_failures_for_one_account(self):
        limiter = LoginAttemptLimiter(self.request, 'Reader')
        for _ in range(MAX_FAILURES_PER_ACCOUNT):
            self.assertFalse(limiter.is_blocked())
            limiter.record_failure()
        self.assertTrue(limiter.is_blocked())

    def test_username_is_case_insensitive(self):
        for _ in range(MAX_FAILURES_PER_ACCOUNT):
            LoginAttemptLimiter(self.request, 'Reader').record_failure()
        self.assertTrue(LoginAttemptLimiter(self.request, 'READER').is_blocked())

    def test_other_accounts_are_not_blocked(self):
        for _ in range(MAX_FAILURES_PER_ACCOUNT):
            LoginAttemptLimiter(self.request, 'reader').record_failure()
        self.assertFalse(LoginAttemptLimiter(self.request, 'someone-else').is_blocked())

    def test_address_limit_blocks_every_account(self):
        for index in range(MAX_FAILURES_PER_ADDRESS):
            LoginAttemptLimiter(self.request, f'user{index}').record_failure()
        self.assertTrue(LoginAttemptLimiter(self.request, 'fresh').is_blocked())

    def test_reset_clears_the_account_counter(self):
        limiter = LoginAttemptLimiter(self.request, 'reader')
        for _ in range(MAX_FAILURES_PER_ACCOUNT):
            limiter.record_failure()
        limiter.reset()
        self.assertFalse(limiter.is_blocked())

    def test_different_addresses_are_tracked_separately(self):
        for _ in range(MAX_FAILURES_PER_ACCOUNT):
            LoginAttemptLimiter(self.request, 'reader').record_failure()
        other = RequestFactory().post('/', REMOTE_ADDR='8.8.8.8')
        self.assertFalse(LoginAttemptLimiter(other, 'reader').is_blocked())


class LoginThrottleViewTests(TestCase):
    def setUp(self):
        cache.clear()
        AppUser.objects.create_user(username='reader', email='r@example.com', password=PASSWORD)
        self.url = reverse('accounts:login')

    def tearDown(self):
        cache.clear()

    def attempt(self, password):
        return self.client.post(self.url, {'username': 'reader', 'password': password})

    def test_wrong_passwords_are_rejected_then_blocked(self):
        for _ in range(MAX_FAILURES_PER_ACCOUNT):
            self.assertEqual(self.attempt('wrong').status_code, 200)
        response = self.attempt('wrong')
        self.assertEqual(response.status_code, 429)
        self.assertContains(response, 'Too many failed login attempts', status_code=429)

    def test_correct_password_is_refused_while_blocked(self):
        for _ in range(MAX_FAILURES_PER_ACCOUNT):
            self.attempt('wrong')
        self.assertEqual(self.attempt(PASSWORD).status_code, 429)
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_successful_login_resets_the_counter(self):
        for _ in range(MAX_FAILURES_PER_ACCOUNT - 1):
            self.attempt('wrong')
        self.assertEqual(self.attempt(PASSWORD).status_code, 302)
        self.client.logout()
        for _ in range(MAX_FAILURES_PER_ACCOUNT - 1):
            self.assertEqual(self.attempt('wrong').status_code, 200)

    def test_blocking_does_not_affect_other_pages(self):
        for _ in range(MAX_FAILURES_PER_ACCOUNT + 1):
            self.attempt('wrong')
        self.assertEqual(self.client.get(reverse('core:home')).status_code, 200)


class SecurityHeaderTests(TestCase):
    def test_content_security_policy_is_sent(self):
        policy = self.client.get(reverse('core:home'))['Content-Security-Policy']
        self.assertIn("default-src 'self'", policy)
        self.assertIn("script-src 'self'", policy)
        self.assertIn("object-src 'none'", policy)
        self.assertIn("frame-ancestors 'none'", policy)
        self.assertNotIn("script-src 'self' 'unsafe-inline'", policy)

    def test_extra_hardening_headers(self):
        response = self.client.get(reverse('core:home'))
        self.assertIn('camera=()', response['Permissions-Policy'])
        self.assertEqual(response['Cross-Origin-Resource-Policy'], 'same-site')
        self.assertEqual(response['X-Content-Type-Options'], 'nosniff')

    def test_anonymous_pages_are_not_forced_private(self):
        self.assertNotIn('private', self.client.get(reverse('core:home')).get('Cache-Control', ''))

    def test_authenticated_pages_are_not_cached(self):
        AppUser.objects.create_user(username='reader', email='r@example.com', password=PASSWORD)
        self.client.login(username='reader', password=PASSWORD)
        control = self.client.get(reverse('core:home'))['Cache-Control']
        self.assertIn('private', control)
        self.assertIn('no-cache', control)

    def test_api_docs_allow_the_swagger_cdn_only_there(self):
        docs = self.client.get(reverse('api:docs'))
        self.assertIn('cdn.jsdelivr.net', docs['Content-Security-Policy'])
        home = self.client.get(reverse('core:home'))
        self.assertNotIn('cdn.jsdelivr.net', home['Content-Security-Policy'])

    def test_no_inline_scripts_in_public_pages(self):
        for name in ('core:home', 'accounts:login', 'accounts:register'):
            html = self.client.get(reverse(name)).content.decode()
            self.assertNotRegex(html, r'<script(?![^>]*\bsrc=)[^>]*>', name)


class HomeCacheTests(TestCase):
    def setUp(self):
        cache.clear()
        self.owner = AppUser.objects.create_user(username='owner', email='o@example.com', password=PASSWORD)

    def tearDown(self):
        cache.clear()

    def test_cached_list_builds_once(self):
        calls = []

        def builder():
            calls.append(1)
            return [1, 2, 3]

        self.assertEqual(home_cache.cached_list('demo', builder), [1, 2, 3])
        self.assertEqual(home_cache.cached_list('demo', builder), [1, 2, 3])
        self.assertEqual(len(calls), 1)

    def test_invalidation_forces_a_rebuild(self):
        calls = []

        def builder():
            calls.append(1)
            return [len(calls)]

        home_cache.cached_list('demo', builder)
        home_cache.invalidate_home_cache()
        self.assertEqual(home_cache.cached_list('demo', builder), [2])

    def test_invalidation_works_when_the_counter_is_missing(self):
        cache.delete(home_cache.VERSION_KEY)
        home_cache.invalidate_home_cache()
        self.assertGreaterEqual(home_cache.home_cache_version(), 2)

    def test_new_book_appears_on_the_home_page_immediately(self):
        self.client.get(reverse('core:home'))
        Book.objects.create(title='Fresh Arrival')
        self.assertContains(self.client.get(reverse('core:home')), 'Fresh Arrival')

    def test_deleted_book_disappears_from_the_home_page(self):
        book = Book.objects.create(title='Short Lived')
        self.assertContains(self.client.get(reverse('core:home')), 'Short Lived')
        book.delete()
        self.assertNotContains(self.client.get(reverse('core:home')), 'Short Lived')

    def test_new_club_appears_on_the_home_page_immediately(self):
        self.client.get(reverse('core:home'))
        Club.objects.create(name='Brand New Club', owner=self.owner)
        self.assertContains(self.client.get(reverse('core:home')), 'Brand New Club')

    def test_changing_book_authors_invalidates_the_cache(self):
        book = Book.objects.create(title='Anonymous')
        self.client.get(reverse('core:home'))
        version = home_cache.home_cache_version()
        book.authors.add(Author.objects.create(name='New Author'))
        self.assertGreater(home_cache.home_cache_version(), version)

    def test_repeated_home_requests_hit_the_cache(self):
        Book.objects.create(title='Cached')
        self.client.get(reverse('core:home'))
        with self.assertNumQueries(0):
            home_cache.cached_list('latest-books', lambda: [])
