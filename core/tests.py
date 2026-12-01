from datetime import timedelta
from io import BytesIO

from django.contrib.auth.models import AnonymousUser
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.template import Context, Template
from django.test import SimpleTestCase, TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import AppUser
from core.validators import FileSizeValidator, validate_not_in_future, validate_not_in_past


class ValidatorTests(SimpleTestCase):
    def test_file_size_validator_accepts_small_file(self):
        FileSizeValidator(max_mb=1)(SimpleUploadedFile('a.txt', b'x' * 10))

    def test_file_size_validator_rejects_large_file(self):
        with self.assertRaises(ValidationError):
            FileSizeValidator(max_mb=1)(SimpleUploadedFile('a.txt', b'x' * (1024 * 1024 + 1)))

    def test_date_validators(self):
        today = timezone.localdate()
        validate_not_in_future(today)
        validate_not_in_past(today)
        with self.assertRaises(ValidationError):
            validate_not_in_future(today + timedelta(days=1))
        with self.assertRaises(ValidationError):
            validate_not_in_past(today - timedelta(days=1))


class TemplateTagTests(TestCase):
    def render(self, source, **context):
        return Template('{% load core_tags %}' + source).render(Context(context))

    def test_initials_filter(self):
        self.assertEqual(self.render('{{ name|initials }}', name='john smith'), 'JS')
        self.assertEqual(self.render('{{ name|initials }}', name=''), '?')

    def test_has_group_filter(self):
        user = AppUser.objects.create_user('reader', 'reader@example.com', 'Str0ng-Passw0rd!')
        self.assertEqual(self.render('{{ user|has_group:"Members" }}', user=user), 'True')
        self.assertEqual(self.render('{{ user|has_group:"Moderators" }}', user=user), 'False')
        self.assertEqual(self.render('{{ user|has_group:"Members" }}', user=AnonymousUser()), 'False')


class PublicPageTests(TestCase):
    def test_home_and_about_are_public(self):
        for name in ('core:home', 'core:about'):
            self.assertEqual(self.client.get(reverse(name)).status_code, 200)

    def test_anonymous_navigation_shows_login_and_signup(self):
        response = self.client.get(reverse('core:home'))
        self.assertContains(response, reverse('accounts:login'))
        self.assertContains(response, reverse('accounts:register'))
        self.assertNotContains(response, 'Log out')

    def test_authenticated_navigation_shows_logout(self):
        self.client.force_login(AppUser.objects.create_user('reader', 'reader@example.com', 'Str0ng-Passw0rd!'))
        self.assertContains(self.client.get(reverse('core:home')), 'Log out')

    def test_every_page_has_footer(self):
        self.assertContains(self.client.get(reverse('core:about')), '<footer')

    def test_custom_404_page(self):
        response = self.client.get('/this-page-does-not-exist/')
        self.assertContains(response, 'Sorry, we could not find the page', status_code=404)
